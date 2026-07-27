from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from statsmodels.tsa.stattools import coint


@dataclass(frozen=True)
class PairCandidate:
    y: str
    x: str
    corr: float
    coint_pvalue: float
    hedge_ols: float

    @property
    def key(self) -> str:
        return f"{self.y}/{self.x}"


def _rolling_corr(a: pd.Series, b: pd.Series, window: int) -> float:
    if len(a) < window:
        window = len(a)
    return float(a.iloc[-window:].corr(b.iloc[-window:]))


def _ols_hedge(y: pd.Series, x: pd.Series) -> float:
    x_ = np.asarray(x, dtype=float)
    y_ = np.asarray(y, dtype=float)
    x_des = np.column_stack([x_, np.ones(len(x_))])
    beta, _ = np.linalg.lstsq(x_des, y_, rcond=None)[0]
    return float(beta)


def screen_pairs(
    panel: pd.DataFrame,
    corr_window: int = 500,
    min_abs_corr: float = 0.70,
    cointegration_pvalue: float = 0.05,
    max_pairs: int = 30,
) -> list[PairCandidate]:
    """Correlation pre-filter then Engle-Granger cointegration ranking."""
    symbols = list(panel.columns)
    candidates: list[PairCandidate] = []

    n_sym = len(symbols)
    n_combos = n_sym * (n_sym - 1) // 2
    checked = 0
    for i, y in enumerate(symbols):
        for x in symbols[i + 1 :]:
            checked += 1
            if checked % 25 == 0:
                print(
                    f"screen progress {checked}/{n_combos} kept={len(candidates)}",
                    flush=True,
                )
            corr = _rolling_corr(panel[y], panel[x], corr_window)
            if not np.isfinite(corr) or abs(corr) < min_abs_corr:
                continue
            # Fixed lag keeps screening tractable on large universes
            score = coint(panel[y], panel[x], trend="c", autolag=None, maxlag=1)
            pvalue = float(score[1])
            if pvalue > cointegration_pvalue:
                continue
            hedge = _ols_hedge(panel[y], panel[x])
            candidates.append(
                PairCandidate(
                    y=y,
                    x=x,
                    corr=corr,
                    coint_pvalue=pvalue,
                    hedge_ols=hedge,
                )
            )

    candidates.sort(key=lambda c: c.coint_pvalue)
    return candidates[:max_pairs]


def candidates_to_frame(candidates: list[PairCandidate]) -> pd.DataFrame:
    if not candidates:
        return pd.DataFrame(
            columns=["pair", "y", "x", "corr", "coint_pvalue", "hedge_ols"]
        )
    rows = [
        {
            "pair": c.key,
            "y": c.y,
            "x": c.x,
            "corr": c.corr,
            "coint_pvalue": c.coint_pvalue,
            "hedge_ols": c.hedge_ols,
        }
        for c in candidates
    ]
    return pd.DataFrame(rows)
