import gzip
import json
from pathlib import Path


def root(cfg, mock):
    r = Path(cfg["results_dir"])
    return r / "mock" if mock else r


def raw_path(cfg, user, run_id, mock=False):
    return root(cfg, mock) / "raw" / user / f"{run_id}.jsonl.gz"


def summary_path(cfg, user, run_id, mock=False):
    return root(cfg, mock) / "summaries" / user / f"{run_id}.json"


def write_raw(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        for line in lines:
            f.write(json.dumps(line) + "\n")


def read_raw(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def find_raw(cfg, run_id):
    hits = list(Path(cfg["results_dir"]).glob(f"**/raw/*/{run_id}.jsonl.gz"))
    return hits[0] if hits else None


def load_summaries(cfg, mock=False):
    return [json.loads(p.read_text()) for p in sorted((root(cfg, mock) / "summaries").glob("*/*.json"))]
