from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load(path):
    with open(path) as f:
        return yaml.safe_load(f) or {}


def load_config(config_dir=None, results_dir=None, cache_dir=None):
    d = Path(config_dir) if config_dir else ROOT / "config"
    return {
        "sim": _load(d / "sim.yaml"),
        "models": _load(d / "models.yaml"),
        "pricing": _load(d / "pricing.yaml"),
        "conditions": _load(d / "conditions.yaml"),
        "results_dir": Path(results_dir) if results_dir else ROOT / "results",
        "cache_dir": Path(cache_dir) if cache_dir else ROOT / "cache",
    }
