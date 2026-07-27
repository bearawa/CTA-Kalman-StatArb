#!/usr/bin/env python
"""Train/test grid search, then rerun formal MT5 ranking with best params."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from cta.config import OUTPUT_DIR, load_autotune, load_strategy, load_universe
from cta.data.mt5_loader import MT5Client, load_bars_map
from cta.pipeline import _default_spec, backtest_candidates
from cta.reports.report import save_backtest_report, summarize_results
from cta.research.autotune import apply_params_to_strategy, run_autotune
from cta.research.screener import candidates_to_frame, screen_pairs


def main() -> None:
    parser = argparse.ArgumentParser(description="Autotune Kalman pair params + rerank")
    parser.add_argument("--timeframe", default=None)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument(
        "--skip-rerank",
        action="store_true",
        help="Only write autotune outputs; do not rewrite ranking.csv",
    )
    parser.add_argument(
        "--max-pairs",
        type=int,
        default=None,
        help="Override screener max_pairs for faster tuning",
    )
    args = parser.parse_args()

    universe = load_universe()
    strategy = load_strategy()
    at_cfg = load_autotune()
    tf = args.timeframe or str(universe["timeframe"])
    bars = int(universe["lookback_bars"])
    syms = list(universe["symbols"])

    out_tf = OUTPUT_DIR / tf
    out_at = out_tf / "autotune"
    out_at.mkdir(parents=True, exist_ok=True)

    def log(msg: str) -> None:
        print(msg, flush=True)

    log(f"Loading MT5 bars tf={tf} symbols={len(syms)} ...")
    with MT5Client() as client:
        frames, specs, skipped = load_bars_map(
            client, syms, tf, bars, use_cache=not args.no_cache
        )
        closes = {s: df["close"].rename(s) for s, df in frames.items()}
        panel = pd.concat(closes.values(), axis=1, sort=False).dropna(how="any")

    if skipped:
        log(f"skipped={skipped}")
    log(f"symbols_used={list(panel.columns)} n_bars={len(panel)}")

    screen_cfg = strategy["screener"]
    max_pairs = int(args.max_pairs or screen_cfg["max_pairs"])
    log(
        f"Screening pairs corr>={screen_cfg['min_abs_corr']} "
        f"coint_p<={screen_cfg['cointegration_pvalue']} max_pairs={max_pairs} ..."
    )
    candidates = screen_pairs(
        panel,
        corr_window=int(screen_cfg["corr_window"]),
        min_abs_corr=float(screen_cfg["min_abs_corr"]),
        cointegration_pvalue=float(screen_cfg["cointegration_pvalue"]),
        max_pairs=max_pairs,
    )
    cand_df = candidates_to_frame(candidates)
    out_tf.mkdir(parents=True, exist_ok=True)
    cand_df.to_csv(out_tf / "candidates.csv", index=False)
    log(f"candidates={len(candidates)}")
    if not candidates:
        raise SystemExit("No candidates after screening; aborting autotune")

    log(f"Running autotune grid -> {out_at}")
    payload = run_autotune(
        frames=frames,
        specs=specs,
        candidates=candidates,
        strategy=strategy,
        autotune_cfg=at_cfg,
        out_dir=out_at,
        default_spec_factory=_default_spec,
    )
    log(f"best_params={payload['best_params']}")
    log(f"mean_train_sharpe={payload.get('mean_train_sharpe')}")
    log(f"mean_test_sharpe_global={payload.get('mean_test_sharpe_global')}")

    if args.skip_rerank:
        return

    tuned = apply_params_to_strategy(strategy, payload["best_params"])
    log("Rerunning formal MT5 ranking with best_params ...")
    results = backtest_candidates(
        panel,
        candidates,
        tuned,
        specs=specs,
        frames=frames,
        realistic=True,
    )
    ranking_path = save_backtest_report(results, out_tf)
    summary = summarize_results(results)
    log(f"ranking={ranking_path}")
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
            ]
            if c in summary.columns
        ]
        log(summary[cols].head(15).to_string(index=False))


if __name__ == "__main__":
    main()
