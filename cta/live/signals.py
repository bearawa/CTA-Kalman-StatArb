from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from cta.config import load_strategy
from cta.data.mt5_loader import MT5Client
from cta.live.book import LivePair
from cta.strategy.pairs_mean_reversion import SignalConfig, generate_signals


@dataclass(frozen=True)
class LiveSignal:
    pair: LivePair
    target: float
    zscore: float
    beta: float
    alpha: float
    spread: float
    spread_vol: float
    y_prices: pd.Series | None = None
    x_prices: pd.Series | None = None
    z_window: int = 60


def _signal_cfg(strategy: dict) -> tuple[SignalConfig, dict]:
    s = strategy["signals"]
    k = strategy["kalman"]
    cfg = SignalConfig(
        z_window=int(s["z_window"]),
        entry_z=float(s["entry_z"]),
        exit_z=float(s["exit_z"]),
        stop_z=float(s["stop_z"]),
        max_hold_bars=int(s["max_hold_bars"]),
    )
    return cfg, k


def compute_live_signal(
    client: MT5Client,
    pair: LivePair,
    timeframe: str,
    lookback_bars: int,
) -> LiveSignal:
    strategy = load_strategy()
    cfg, k = _signal_cfg(strategy)

    y_df = client.copy_rates(pair.y, timeframe, lookback_bars)
    x_df = client.copy_rates(pair.x, timeframe, lookback_bars)
    y = y_df["close"].rename(pair.y)
    x = x_df["close"].rename(pair.x)
    panel = pd.concat([y, x], axis=1).dropna()
    if len(panel) < cfg.z_window + 20:
        raise RuntimeError(f"Insufficient bars for {pair.key}: {len(panel)}")

    sig = generate_signals(
        panel[pair.y],
        panel[pair.x],
        cfg,
        kalman_delta=float(k["delta"]),
        kalman_ve=float(k["ve"]),
        kalman_p0=float(k["p0"]),
    )
    last = sig.iloc[-1]
    z_window = cfg.z_window
    vol = float(sig["spread"].iloc[-z_window:].std(ddof=0) or 0.0)
    return LiveSignal(
        pair=pair,
        target=float(last["position"]),
        zscore=float(last["zscore"]) if pd.notna(last["zscore"]) else 0.0,
        beta=float(last["beta"]),
        alpha=float(last["alpha"]),
        spread=float(last["spread"]),
        spread_vol=vol if vol > 0 else 1e-4,
        y_prices=panel[pair.y],
        x_prices=panel[pair.x],
        z_window=z_window,
    )
