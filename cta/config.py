from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_UNIVERSE = ROOT / "configs" / "universe.yaml"
DEFAULT_STRATEGY = ROOT / "configs" / "strategy.yaml"
DEFAULT_AUTOTUNE = ROOT / "configs" / "autotune.yaml"
CACHE_DIR = ROOT / "data" / "cache"
OUTPUT_DIR = ROOT / "outputs"


def load_yaml(path: Path | str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in {path}")
    return data


def load_universe(path: Path | str | None = None) -> dict[str, Any]:
    return load_yaml(path or DEFAULT_UNIVERSE)


def load_strategy(path: Path | str | None = None) -> dict[str, Any]:
    return load_yaml(path or DEFAULT_STRATEGY)


def load_autotune(path: Path | str | None = None) -> dict[str, Any]:
    return load_yaml(path or DEFAULT_AUTOTUNE)
