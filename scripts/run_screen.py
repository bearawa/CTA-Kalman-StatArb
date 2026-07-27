#!/usr/bin/env python
"""Screen cointegrated pairs from MT5 (or synthetic) data."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cta.config import OUTPUT_DIR, load_strategy, load_universe
from cta.data.mt5_loader import MT5Client, load_panel, synthetic_panel
from cta.research.screener import candidates_to_frame, screen_pairs


def main() -> None:
    parser = argparse.ArgumentParser(description="Pair screener")
    parser.add_argument("--timeframe", default=None)
    parser.add_argument("--synthetic", action="store_true", help="Use synthetic prices")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args()

    universe = load_universe()
    strategy = load_strategy()
    tf = args.timeframe or universe["timeframe"]
    bars = int(universe["lookback_bars"])
    symbols = list(universe["symbols"])
    out = OUTPUT_DIR / tf
    out.mkdir(parents=True, exist_ok=True)

    if args.synthetic:
        panel = synthetic_panel(symbols[:10], n=min(bars, 3000))
        skipped = []
    else:
        with MT5Client() as client:
            panel, _, skipped = load_panel(
                client, symbols, tf, bars, use_cache=not args.no_cache
            )

    cfg = strategy["screener"]
    candidates = screen_pairs(
        panel,
        corr_window=int(cfg["corr_window"]),
        min_abs_corr=float(cfg["min_abs_corr"]),
        cointegration_pvalue=float(cfg["cointegration_pvalue"]),
        max_pairs=int(cfg["max_pairs"]),
    )
    df = candidates_to_frame(candidates)
    path = out / "candidates.csv"
    df.to_csv(path, index=False)
    print(f"symbols={list(panel.columns)}")
    if skipped:
        print(f"skipped={skipped}")
    print(f"candidates={len(candidates)} -> {path}")
    if not df.empty:
        print(df.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
