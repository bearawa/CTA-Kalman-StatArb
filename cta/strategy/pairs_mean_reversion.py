from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from cta.models.kalman import KalmanHedgeResult, kalman_hedge_ratio


@dataclass(frozen=True)
class SignalConfig:
    z_window: int = 60
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float = 4.0
    max_hold_bars: int = 120


def compute_zscore(spread: pd.Series, window: int) -> pd.Series:
    mu = spread.rolling(window, min_periods=max(10, window // 3)).mean()
    sd = spread.rolling(window, min_periods=max(10, window // 3)).std(ddof=0)
    z = (spread - mu) / sd.replace(0.0, np.nan)
    return z.rename("zscore")


def generate_signals(
    y: pd.Series,
    x: pd.Series,
    cfg: SignalConfig,
    kalman_delta: float = 1e-4,
    kalman_ve: float = 1e-3,
    kalman_p0: float = 1.0,
    hedge: KalmanHedgeResult | None = None,
) -> pd.DataFrame:
    """
    Position in spread units:
      +1 = long spread (long y, short beta*x)
      -1 = short spread
       0 = flat
    """
    hedge = hedge or kalman_hedge_ratio(
        y, x, delta=kalman_delta, ve=kalman_ve, p0=kalman_p0
    )
    z = compute_zscore(hedge.spread, cfg.z_window)

    pos = np.zeros(len(z), dtype=float)
    hold = 0
    state = 0.0

    z_arr = z.to_numpy()
    for i in range(len(z_arr)):
        zi = z_arr[i]
        if not np.isfinite(zi):
            pos[i] = state
            continue

        if state == 0.0:
            if zi > cfg.entry_z:
                state = -1.0
                hold = 0
            elif zi < -cfg.entry_z:
                state = 1.0
                hold = 0
        else:
            hold += 1
            exit_mean = abs(zi) <= cfg.exit_z
            stop = abs(zi) >= cfg.stop_z
            timeout = hold >= cfg.max_hold_bars
            if exit_mean or stop or timeout:
                state = 0.0
                hold = 0
        pos[i] = state

    out = pd.DataFrame(
        {
            "y": y.reindex(hedge.spread.index),
            "x": x.reindex(hedge.spread.index),
            "beta": hedge.beta,
            "alpha": hedge.alpha,
            "spread": hedge.spread,
            "zscore": z,
            "position": pd.Series(pos, index=hedge.spread.index, name="position"),
        },
        index=hedge.spread.index,
    )
    return out
