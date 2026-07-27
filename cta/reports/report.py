from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from cta.backtest.engine import BacktestResult


def summarize_results(results: list[BacktestResult]) -> pd.DataFrame:
    rows = []
    for r in results:
        row = {"pair": r.pair, "y": r.y, "x": r.x}
        row.update(r.metrics)
        rows.append(row)
    df = pd.DataFrame(rows)
    if not df.empty and "sharpe" in df.columns:
        df = df.sort_values("sharpe", ascending=False).reset_index(drop=True)
    return df


def plot_pair_diagnostics(result: BacktestResult, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    sig = result.signals
    fig, axes = plt.subplots(4, 1, figsize=(12, 10), sharex=True)

    axes[0].plot(sig.index, sig["spread"], color="#1f4e79", lw=1.0)
    axes[0].set_ylabel("spread")
    axes[0].set_title(f"{result.pair} Kalman spread / signals")

    axes[1].plot(sig.index, sig["zscore"], color="#c45c26", lw=1.0)
    axes[1].axhline(0.0, color="gray", lw=0.8)
    axes[1].set_ylabel("zscore")

    axes[2].plot(sig.index, sig["beta"], label="beta", color="#2e7d32", lw=1.0)
    axes[2].plot(sig.index, sig["alpha"], label="alpha", color="#6a1b9a", lw=1.0)
    axes[2].legend(loc="upper left")
    axes[2].set_ylabel("state")

    axes[3].plot(result.equity_curve.index, result.equity_curve, color="#0d47a1", lw=1.2)
    axes[3].set_ylabel("equity")
    axes[3].set_xlabel("time")

    fig.tight_layout()
    path = out_dir / f"{result.y}_{result.x}_diagnostics.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def save_backtest_report(
    results: list[BacktestResult],
    out_dir: Path,
    ranking_name: str = "ranking.csv",
    plot_top: int = 5,
) -> Path:
    import shutil

    out_dir.mkdir(parents=True, exist_ok=True)
    summary = summarize_results(results)
    ranking_path = out_dir / ranking_name
    summary.to_csv(ranking_path, index=False)

    pairs_root = out_dir / "pairs"
    if pairs_root.exists():
        shutil.rmtree(pairs_root)
    pairs_root.mkdir(parents=True, exist_ok=True)

    for r in results:
        pair_dir = pairs_root / f"{r.y}_{r.x}"
        pair_dir.mkdir(parents=True, exist_ok=True)
        r.signals.to_csv(pair_dir / "signals.csv")
        r.equity_curve.to_csv(pair_dir / "equity.csv", header=True)
        if not r.trades.empty:
            r.trades.to_csv(pair_dir / "trades.csv", index=False)
        fills = getattr(r, "fills", None)
        if fills is not None and not fills.empty:
            fills.to_csv(pair_dir / "fills.csv", index=False)

    for r in summary.head(plot_top).itertuples(index=False):
        match = next((x for x in results if x.pair == r.pair), None)
        if match is not None:
            plot_pair_diagnostics(match, out_dir / "plots")

    return ranking_path
