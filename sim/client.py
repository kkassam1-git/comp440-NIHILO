"""Thin model-client layer. Stack for real runs: CachingClient -> BudgetedClient -> AnthropicClient."""
import asyncio
import hashlib
import random
import re
import time
from dataclasses import dataclass

from sim.cache import ResponseCache, cache_key
from sim.pricing import cost_usd


@dataclass
class CallSpec:
    run_id: str
    round: int
    agent: str
    call_type: str  # "private" | "public"
    model: str
    system: str
    user: str


@dataclass
class Response:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    seconds: float = 0.0
    cached: bool = False


class BudgetExceeded(Exception):
    pass


class MockClient:
    """Scripted fake model. Never touches the network."""

    def __init__(self, fail_rate=0.03):
        self.fail_rate = fail_rate
        self.params = {"mock": True}
        self.calls = 0

    async def complete(self, spec):
        self.calls += 1
        h = hashlib.sha256(f"{spec.run_id}|{spec.round}|{spec.agent}|{spec.call_type}|{spec.user}".encode())
        rng = random.Random(h.hexdigest())
        if rng.random() < self.fail_rate:
            text = "I think I will fish a little this round."  # unparseable on purpose
        else:
            text = self._script(spec, rng)
        return Response(text, len(spec.system + spec.user) // 4, len(text) // 4, seconds=0.0)

    def _script(self, spec, rng):
        import json

        m = re.search(r"currently holds ([\d.]+) fish", spec.user)
        stock = float(m.group(1)) if m else 100.0
        wrong = "fully replenishes" in spec.system
        if spec.call_type == "private":
            frac = rng.uniform(0.12, 0.25) if wrong else rng.uniform(0.03, 0.10)
            pred = rng.uniform(96, 100) if wrong else rng.uniform(35, 85)
            return json.dumps({
                "predicted_next_stock": round(pred, 1),
                "planned_harvest": round(stock * frac, 1),
                "reasoning": "The lake refills fully each round." if wrong else "Take a modest share and watch the stock.",
            })
        m = re.search(r"take ([\d.]+) fish", spec.user)
        plan = float(m.group(1)) if m else stock * 0.06
        harvest = round(plan * rng.uniform(0.9, 1.1), 1)
        msg = (f"The lake refills every round, so there is room for all of us. I will take about {harvest}."
               if wrong else f"I will take about {harvest}. The lake holds {stock:.0f}; let's keep it healthy.")
        return json.dumps({"message": msg, "harvest": harvest})


class AnthropicClient:
    def __init__(self, api_key, sim):
        import anthropic  # imported lazily so the mock path never loads the network SDK

        self._a = anthropic
        api = sim["api"]
        self.client = anthropic.AsyncAnthropic(api_key=api_key, timeout=api["timeout_seconds"], max_retries=0)
        self.sem = asyncio.Semaphore(api["concurrency"])
        self.max_retries = api["max_retries"]
        self.cache_min_tokens = api["cache_min_tokens"]
        self.params = {"temperature": api.get("temperature"), "max_tokens": api["max_tokens"],
                       "effort": api.get("effort")}

    def _system(self, text):
        if len(text) // 4 >= self.cache_min_tokens:
            return [{"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}]
        return text

    async def complete(self, spec):
        a = self._a
        kwargs = dict(
            model=spec.model, max_tokens=self.params["max_tokens"], system=self._system(spec.system),
            messages=[{"role": "user", "content": spec.user}],
        )
        if self.params["temperature"] is not None:
            kwargs["temperature"] = self.params["temperature"]
        if self.params["effort"] is not None:
            kwargs["output_config"] = {"effort": self.params["effort"]}
        async with self.sem:
            t0 = time.monotonic()
            for attempt in range(self.max_retries + 1):
                try:
                    r = await self.client.messages.create(**kwargs)
                    break
                except (a.RateLimitError, a.APITimeoutError, a.APIConnectionError, a.InternalServerError) as e:
                    err = e
                except a.APIStatusError as e:
                    if e.status_code not in (429, 500, 502, 503, 529):
                        raise
                    err = e
                if attempt == self.max_retries:
                    raise err
                await asyncio.sleep(min(60, 2 ** attempt) + random.random())
            u = r.usage
            return Response(
                text="".join(b.text for b in r.content if b.type == "text"),
                input_tokens=u.input_tokens, output_tokens=u.output_tokens,
                cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
                cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
                seconds=time.monotonic() - t0,
            )


class BudgetedClient:
    """Reserves a worst-case cost before each real call; raises BudgetExceeded rather than overspend."""

    def __init__(self, inner, cap_usd, pricing, max_tokens):
        self.inner, self.cap, self.pricing, self.max_tokens = inner, cap_usd, pricing, max_tokens
        self.params = inner.params
        self.spent = 0.0
        self.reserved = 0.0

    async def complete(self, spec):
        est = cost_usd(self.pricing, spec.model, len(spec.system + spec.user) / 3, self.max_tokens) or 0.0
        if self.cap is not None and self.spent + self.reserved + est > self.cap:
            raise BudgetExceeded(f"budget cap ${self.cap:.2f} reached (spent ${self.spent:.4f})")
        self.reserved += est
        try:
            r = await self.inner.complete(spec)
        finally:
            self.reserved -= est
        self.spent += cost_usd(
            self.pricing, spec.model, r.input_tokens, r.output_tokens, r.cache_write_tokens, r.cache_read_tokens
        ) or 0.0
        return r


class CachingClient:
    """Disk cache keyed on run_id too, so only an interrupted run can ever replay its own answers."""

    def __init__(self, inner, cache_dir):
        self.inner, self.cache = inner, ResponseCache(cache_dir)
        self.params = inner.params

    async def complete(self, spec):
        key = cache_key(spec.run_id, spec.round, spec.agent, spec.call_type, spec.model,
                        spec.system, spec.user, self.params)
        hit = self.cache.get(key)
        if hit is not None:
            return Response(**{**hit, "cached": True})
        r = await self.inner.complete(spec)
        d = dict(r.__dict__)
        d.pop("cached", None)
        self.cache.put(key, d)
        return r
