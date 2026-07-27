from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from cta.config import ROOT


@dataclass(frozen=True)
class LivePair:
    y: str
    x: str
    magic: int
    rank: int

    @property
    def key(self) -> str:
        return f"{self.y}/{self.x}"


def load_top_pairs(
    ranking_path: str | Path,
    top_n: int,
    magic_base: int,
) -> list[LivePair]:
    path = Path(ranking_path)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        raise FileNotFoundError(
            f"Ranking file not found: {path}. Run scripts/run_backtest.py first."
        )
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError(f"Ranking file is empty: {path}")
    required = {"pair", "y", "x"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Ranking missing columns: {sorted(missing)}")

    pairs: list[LivePair] = []
    for i, row in df.head(int(top_n)).iterrows():
        rank = int(len(pairs))
        pairs.append(
            LivePair(
                y=str(row["y"]),
                x=str(row["x"]),
                magic=int(magic_base) + rank,
                rank=rank,
            )
        )
    if not pairs:
        raise ValueError("No pairs selected for live book")
    return pairs
