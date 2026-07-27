from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pandas as pd

from cta.backtest.engine import BacktestConfig, BacktestResult, run_backtest
from cta.backtest.mt5_engine import run_mt5_backtest
from cta.config import OUTPUT_DIR, load_strategy, load_universe
from cta.data.mt5_loader import (
    MT5Client,
    SymbolSpec,
    load_bars_map,
    load_pair_bars,
    synthetic_panel,
)
from cta.reports.report import save_backtest_report, summarize_results
from cta.research.screener import PairCandidate, candidates_to_frame, screen_pairs
from cta.strategy.pairs_mean_reversion import SignalConfig


def _signal_cfg(strategy: dict) -> SignalConfig:
    s = strategy["signals"]
    return SignalConfig(
        z_window=int(s["z_window"]),
        entry_z=float(s["entry_z"]),
        exit_z=float(s["exit_z"]),
        stop_z=float(s["stop_z"]),
        max_hold_bars=int(s["max_hold_bars"]),
    )


def _bt_cfg(strategy: dict) -> BacktestConfig:
    b = strategy["backtest"]
    return BacktestConfig(
        initial_equity=float(b.get("initial_equity", 100000)),
        risk_per_trade=float(b.get("risk_per_trade", 0.01)),
        cost_per_unit=float(b.get("cost_per_unit", 0.0)),
        commission_per_lot=float(b.get("commission_per_lot", 0.0)),
        slippage_points=float(b.get("slippage_points", 0.0)),
        use_bar_spread=bool(b.get("use_bar_spread", True)),
        max_lots_per_leg=float(b.get("max_lots_per_leg", 5.0)),
        top_n_risk_split=int(b.get("top_n_risk_split", 1)),
    )


def _default_spec(name: str) -> SymbolSpec:
    return SymbolSpec(
        name=name,
        point=0.00001,
        digits=5,
        trade_contract_size=100000.0,
        volume_min=0.01,
        volume_step=0.01,
        currency_profit="USD",
        trade_tick_size=0.00001,
        trade_tick_value=1.0,
    )


def backtest_candidates(
    panel: pd.DataFrame,
    candidates: list[PairCandidate],
    strategy: dict,
    specs: dict[str, SymbolSpec] | None = None,
    frames: dict[str, pd.DataFrame] | None = None,
    realistic: bool = True,
) -> list[BacktestResult]:
    sig_cfg = _signal_cfg(strategy)
    bt_cfg = _bt_cfg(strategy)
    k = strategy["kalman"]
    results: list[BacktestResult] = []
    specs = specs or {}

    for c in candidates:
        if c.y not in panel.columns or c.x not in panel.columns:
            continue
        if realistic and frames is not None and c.y in frames and c.x in frames:
            pair_bars = load_pair_bars(frames, c.y, c.x)
            y_spec = specs.get(c.y) or _default_spec(c.y)
            x_spec = specs.get(c.x) or _default_spec(c.x)
            res = run_mt5_backtest(
                pair_bars,
                c.y,
                c.x,
                y_spec,
                x_spec,
                signal_cfg=sig_cfg,
                bt_cfg=bt_cfg,
                kalman_delta=float(k["delta"]),
                kalman_ve=float(k["ve"]),
                kalman_p0=float(k["p0"]),
            )
        else:
            res = run_backtest(
                panel[c.y],
                panel[c.x],
                c.y,
                c.x,
                signal_cfg=sig_cfg,
                bt_cfg=bt_cfg,
                kalman_delta=float(k["delta"]),
                kalman_ve=float(k["ve"]),
                kalman_p0=float(k["p0"]),
                y_spec=specs.get(c.y),
                x_spec=specs.get(c.x),
            )
        results.append(res)
    return results


def run_research(
    timeframe: str | None = None,
    use_mt5: bool = True,
    use_cache: bool = True,
    out_dir: Path | None = None,
    symbols: Iterable[str] | None = None,
) -> dict:
    universe = load_universe()
    strategy = load_strategy()
    tf = timeframe or str(universe["timeframe"])
    bars = int(universe["lookback_bars"])
    syms = list(symbols or universe["symbols"])

    skipped: list[str] = []
    specs: dict[str, SymbolSpec] = {}
    frames: dict[str, pd.DataFrame] | None = None

    if use_mt5:
        out = Path(out_dir or OUTPUT_DIR / tf)
        with MT5Client() as client:
            frames, specs, skipped = load_bars_map(
                client, syms, tf, bars, use_cache=use_cache
            )
            closes = {s: df["close"].rename(s) for s, df in frames.items()}
            panel = pd.concat(closes.values(), axis=1).dropna(how="any")
        realistic = True
    else:
        # Synthetic demos are isolated — never overwrite formal MT5 rankings
        out = Path(out_dir or OUTPUT_DIR / "synthetic" / tf)
        demo = [
            s
            for s in syms
            if not s.upper().startswith(("USOIL", "XTI", "XBR", "UKOIL"))
        ]
        seed = {"M15": 15, "H1": 1, "H4": 4}.get(tf.upper(), 42)
        panel = synthetic_panel(
            demo[:10] if len(demo) > 10 else demo,
            n=min(bars, 3000),
            seed=seed,
        )
        realistic = False

    out.mkdir(parents=True, exist_ok=True)

    screen_cfg = strategy["screener"]
    candidates = screen_pairs(
        panel,
        corr_window=int(screen_cfg["corr_window"]),
        min_abs_corr=float(screen_cfg["min_abs_corr"]),
        cointegration_pvalue=float(screen_cfg["cointegration_pvalue"]),
        max_pairs=int(screen_cfg["max_pairs"]),
    )
    cand_df = candidates_to_frame(candidates)
    cand_df.to_csv(out / "candidates.csv", index=False)

    results = backtest_candidates(
        panel,
        candidates,
        strategy,
        specs=specs,
        frames=frames,
        realistic=realistic,
    )
    ranking_path = save_backtest_report(results, out)
    summary = summarize_results(results)

    return {
        "timeframe": tf,
        "symbols_used": list(panel.columns),
        "skipped": skipped,
        "n_candidates": len(candidates),
        "ranking_path": str(ranking_path),
        "summary": summary,
        "out_dir": str(out),
        "realistic": realistic,
    }
