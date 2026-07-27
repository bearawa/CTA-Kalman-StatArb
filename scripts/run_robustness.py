#!/usr/bin/env python
"""Multi-timeframe robustness: M15 / H1 / H4 by default."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cta.config import OUTPUT_DIR, load_strategy
from cta.pipeline import run_research


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-TF robustness backtests")
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    strategy = load_strategy()
    tfs = list(strategy.get("robustness_timeframes", ["M15", "H1", "H4"]))
    rows = []
    for tf in tfs:
        print(f"=== Running {tf} ===")
        result = run_research(
            timeframe=tf,
            use_mt5=not args.synthetic,
            use_cache=not args.no_cache,
            out_dir=OUTPUT_DIR / "robustness" / tf,
        )
        summary = result["summary"]
        if summary is None or summary.empty:
            continue
        top = summary.head(5).copy()
        top.insert(0, "timeframe", tf)
        rows.append(top)

    out = OUTPUT_DIR / "robustness"
    out.mkdir(parents=True, exist_ok=True)
    if rows:
        all_df = pd.concat(rows, ignore_index=True)
        path = out / "cross_timeframe_top.csv"
        all_df.to_csv(path, index=False)
        print(f"wrote {path}")
        print(all_df.to_string(index=False))
    else:
        print("No results produced")


if __name__ == "__main__":
    main()
