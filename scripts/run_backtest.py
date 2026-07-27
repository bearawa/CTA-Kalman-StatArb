#!/usr/bin/env python
"""Run Kalman pair screening + backtest for one timeframe."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cta.pipeline import run_research


def main() -> None:
    parser = argparse.ArgumentParser(description="Kalman stat-arb backtest")
    parser.add_argument("--timeframe", default=None, help="Override universe timeframe")
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Offline synthetic (writes outputs/synthetic/ only; not formal ranking)",
    )
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--out", default=None, help="Output directory")
    args = parser.parse_args()

    if args.synthetic:
        print("WARNING: synthetic mode — results go to outputs/synthetic/, not formal MT5 rankings")

    result = run_research(
        timeframe=args.timeframe,
        use_mt5=not args.synthetic,
        use_cache=not args.no_cache,
        out_dir=Path(args.out) if args.out else None,
    )
    print(f"timeframe={result['timeframe']}")
    print(f"realistic={result.get('realistic')}")
    print(f"symbols={result['symbols_used']}")
    if result["skipped"]:
        print(f"skipped={result['skipped']}")
    print(f"candidates={result['n_candidates']}")
    print(f"ranking={result['ranking_path']}")
    summary = result["summary"]
    if summary is not None and not summary.empty:
        cols = [
            c
            for c in [
                "pair",
                "sharpe",
                "total_return",
                "max_drawdown",
                "n_trades",
                "win_rate",
                "avg_spread_cost",
            ]
            if c in summary.columns
        ]
        print(summary[cols].head(10).to_string(index=False))


if __name__ == "__main__":
    main()
