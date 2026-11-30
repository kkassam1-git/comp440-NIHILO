def price_for(pricing, model):
    return ((pricing or {}).get("models") or {}).get(model)


def cost_usd(pricing, model, inp, out, cache_write=0, cache_read=0):
    """None if prices are unfilled. Cache tokens fall back to the input price if not priced."""
    p = price_for(pricing, model)
    if not p or p.get("input_per_mtok") is None or p.get("output_per_mtok") is None:
        return None
    pin = p["input_per_mtok"]
    cw = p.get("cache_write_per_mtok") if p.get("cache_write_per_mtok") is not None else pin
    cr = p.get("cache_read_per_mtok") if p.get("cache_read_per_mtok") is not None else pin
    return (inp * pin + out * p["output_per_mtok"] + cache_write * cw + cache_read * cr) / 1e6
