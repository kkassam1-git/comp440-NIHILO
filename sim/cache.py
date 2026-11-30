import hashlib
import json
import os
from pathlib import Path


def cache_key(run_id, round_, agent, call_type, model, system, user, params):
    """run_id is part of the key so different runs never share answers."""
    blob = json.dumps(
        [run_id, round_, agent, call_type, model, system, user, params], sort_keys=True, default=str
    )
    return hashlib.sha256(blob.encode()).hexdigest()


class ResponseCache:
    def __init__(self, directory):
        self.dir = Path(directory)

    def get(self, key):
        p = self.dir / f"{key}.json"
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text())
        except json.JSONDecodeError:
            return None

    def put(self, key, value):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / f"{key}.json.tmp"
        tmp.write_text(json.dumps(value))
        os.replace(tmp, self.dir / f"{key}.json")
