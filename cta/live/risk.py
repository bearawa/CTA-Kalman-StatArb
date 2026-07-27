from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from cta.data.mt5_loader import SymbolSpec


@dataclass(frozen=True)
class LotPlan:
    y_lots: float
    x_lots: float
    beta: float
    risk_cash: float
    y_dollar_vol: float = 0.0
    x_dollar_vol: float = 0.0


def round_lots(volume: float, spec: SymbolSpec) -> float:
    step = spec.volume_step or 0.01
    vmin = spec.volume_min or step
    if volume < vmin:
        return 0.0
    steps = math.floor(volume / step + 1e-12)
    lots = steps * step
    lots = round(lots / step) * step
    return float(max(0.0, lots))


def dollar_vol_per_lot(
    prices: pd.Series | np.ndarray | None,
    spec: SymbolSpec,
    window: int = 60,
) -> float:
    """
    Approximate 1-lot one-bar dollar volatility:
      price_vol * (tick_value / tick_size)
    """
    tick_size = float(spec.trade_tick_size or spec.point or 1e-5)
    tick_value = float(spec.trade_tick_value or 0.0)
    if tick_value <= 0:
        tick_value = float(spec.trade_contract_size or 1.0) * tick_size

    price_vol = 0.0
    if prices is not None:
        s = pd.Series(prices, dtype=float).dropna()
        if len(s) >= 5:
            w = min(max(5, int(window)), len(s) - 1)
            diffs = s.diff().dropna().iloc[-w:]
            price_vol = float(diffs.std(ddof=0) or 0.0)
        if price_vol <= 0 and len(s):
            # fallback: 10 bps of last price
            price_vol = abs(float(s.iloc[-1])) * 1e-4

    if price_vol <= 0:
        price_vol = tick_size * 10.0

    return max(price_vol * (tick_value / tick_size), 1e-8)


def plan_lots(
    equity: float,
    risk_per_trade: float,
    top_n: int,
    beta: float,
    y_spec: SymbolSpec,
    x_spec: SymbolSpec,
    spread_vol: float = 1e-4,
    max_lots_per_leg: float = 5.0,
    y_prices: pd.Series | np.ndarray | None = None,
    x_prices: pd.Series | np.ndarray | None = None,
    vol_window: int = 60,
) -> LotPlan:
    """
    Size each leg so that dollar volatility ≈ risk_cash / 2.

    High-vol names (XAU/XAG) get smaller lots than low-vol FX for the same budget.
    `beta` is retained for reporting / optional hedge scaling; primary equalizer is dollar vol.
    """
    n = max(1, int(top_n))
    risk_cash = float(equity) * float(risk_per_trade) / n

    if y_prices is not None and x_prices is not None:
        dv_y = dollar_vol_per_lot(y_prices, y_spec, vol_window)
        dv_x = dollar_vol_per_lot(x_prices, x_spec, vol_window)
        # Each leg gets half the risk budget in dollar-vol space
        y_lots_raw = risk_cash / (2.0 * dv_y)
        x_lots_raw = risk_cash / (2.0 * dv_x)
        # Mild beta scaling on hedge leg (capped) so extreme betas don't explode size
        b = abs(float(beta)) if np.isfinite(beta) else 1.0
        if b > 1e-8:
            # Keep hedge notionally related to beta without undoing vol parity
            x_lots_raw *= float(np.clip(b, 0.25, 4.0))
            # Renormalize so combined dollar vol still ~ risk_cash
            comb = y_lots_raw * dv_y + x_lots_raw * dv_x
            if comb > 0:
                scale = risk_cash / comb
                y_lots_raw *= scale
                x_lots_raw *= scale
    else:
        # Legacy fallback (price-space spread vol)
        vol = float(spread_vol) if spread_vol and spread_vol > 0 else 1e-4
        spread_units = risk_cash / vol
        y_contract = y_spec.trade_contract_size or 100000.0
        x_contract = x_spec.trade_contract_size or 100000.0
        y_lots_raw = abs(spread_units) / y_contract
        x_lots_raw = abs(float(beta)) * abs(spread_units) / x_contract
        dv_y = dollar_vol_per_lot(None, y_spec, vol_window)
        dv_x = dollar_vol_per_lot(None, x_spec, vol_window)

    y_lots = min(round_lots(y_lots_raw, y_spec), float(max_lots_per_leg))
    x_lots = min(round_lots(x_lots_raw, x_spec), float(max_lots_per_leg))

    if y_lots <= 0 or x_lots <= 0:
        return LotPlan(0.0, 0.0, float(beta), risk_cash, dv_y, dv_x)

    return LotPlan(
        y_lots=y_lots,
        x_lots=x_lots,
        beta=float(beta),
        risk_cash=risk_cash,
        y_dollar_vol=dv_y,
        x_dollar_vol=dv_x,
    )
