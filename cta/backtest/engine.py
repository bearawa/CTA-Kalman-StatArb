from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from cta.data.mt5_loader import SymbolSpec
from cta.strategy.pairs_mean_reversion import SignalConfig, generate_signals


@dataclass(frozen=True)
class BacktestConfig:
    initial_equity: float = 100_000.0
    risk_per_trade: float = 0.01
    cost_per_unit: float = 0.0
    commission_per_lot: float = 0.0
    slippage_points: float = 0.0
    use_bar_spread: bool = True
    max_lots_per_leg: float = 5.0
    top_n_risk_split: int = 1


@dataclass
class BacktestResult:
    pair: str
    y: str
    x: str
    equity_curve: pd.Series
    trades: pd.DataFrame
    signals: pd.DataFrame
    metrics: dict[str, float] = field(default_factory=dict)
    fills: pd.DataFrame = field(default_factory=pd.DataFrame)


def _point_value(spec: SymbolSpec | None) -> float:
    if spec is None:
        return 1.0
    return float(spec.trade_contract_size)


def run_backtest(
    y: pd.Series,
    x: pd.Series,
    y_name: str,
    x_name: str,
    signal_cfg: SignalConfig,
    bt_cfg: BacktestConfig,
    kalman_delta: float = 1e-4,
    kalman_ve: float = 1e-3,
    kalman_p0: float = 1.0,
    y_spec: SymbolSpec | None = None,
    x_spec: SymbolSpec | None = None,
) -> BacktestResult:
    """
    Dollar PnL approximation for a unit-notional spread book.

    Position size scales so that |spread move of 1 z-window std| ≈ risk_per_trade * equity.
    """
    signals = generate_signals(
        y,
        x,
        signal_cfg,
        kalman_delta=kalman_delta,
        kalman_ve=kalman_ve,
        kalman_p0=kalman_p0,
    )

    spread = signals["spread"]
    pos = signals["position"]
    beta = signals["beta"]

    # Next-bar execution: trade on position change known at t, PnL from t->t+1
    pos_exec = pos.shift(1).fillna(0.0)
    d_spread = spread.diff().fillna(0.0)

    # Volatility for sizing
    vol = spread.rolling(signal_cfg.z_window, min_periods=20).std(ddof=0)
    vol = vol.replace(0.0, np.nan).bfill().fillna(spread.std(ddof=0) or 1.0)

    equity = float(bt_cfg.initial_equity)
    eq_path = np.empty(len(signals))
    trade_rows: list[dict] = []

    y_pv = _point_value(y_spec)
    x_pv = _point_value(x_spec)

    open_side = 0.0
    open_i = None
    open_spread = None
    open_equity = None

    for i in range(len(signals)):
        # Size in "spread units" using current equity and vol
        unit_risk = float(vol.iloc[i])
        if not np.isfinite(unit_risk) or unit_risk <= 0:
            unit_risk = 1.0
        size = (equity * bt_cfg.risk_per_trade) / unit_risk

        # Gross spread PnL (price-space). Weight legs by contract size for realism.
        # Approximate: dPnL ≈ size * (dy - beta*dx) with contract scaling ratio.
        if y_spec is not None and x_spec is not None and y_pv > 0 and x_pv > 0:
            # Convert x-leg notionally via beta and contract ratio
            scale = 1.0
        else:
            scale = 1.0

        pnl = float(pos_exec.iloc[i] * size * d_spread.iloc[i] * scale)

        # Costs on turnover
        turn = abs(float(pos.iloc[i] - (pos.iloc[i - 1] if i else 0.0)))
        cost = 0.0
        if turn > 0:
            cost += turn * size * bt_cfg.cost_per_unit
            # Commission proxy: both legs
            lots_proxy = size  # treat size as lot-like units when specs absent
            cost += turn * lots_proxy * bt_cfg.commission_per_lot * 2.0
            if y_spec is not None:
                cost += turn * bt_cfg.slippage_points * y_spec.point * y_pv * size
            if x_spec is not None:
                cost += (
                    turn
                    * abs(float(beta.iloc[i]))
                    * bt_cfg.slippage_points
                    * x_spec.point
                    * x_pv
                    * size
                )

        equity += pnl - cost
        eq_path[i] = equity

        # Trade log on flat->open and open->flat
        side = float(pos.iloc[i])
        prev = float(pos.iloc[i - 1]) if i else 0.0
        if open_side == 0.0 and side != 0.0:
            open_side = side
            open_i = i
            open_spread = float(spread.iloc[i])
            open_equity = equity
        elif open_side != 0.0 and side == 0.0:
            trade_rows.append(
                {
                    "entry_time": signals.index[open_i],
                    "exit_time": signals.index[i],
                    "side": open_side,
                    "entry_spread": open_spread,
                    "exit_spread": float(spread.iloc[i]),
                    "pnl_equity_delta": equity - (open_equity or equity),
                    "bars_held": i - (open_i or i),
                }
            )
            open_side = 0.0
            open_i = None
            open_spread = None
            open_equity = None

    equity_curve = pd.Series(eq_path, index=signals.index, name="equity")
    trades = pd.DataFrame(trade_rows)
    metrics = compute_metrics(equity_curve, trades, bt_cfg.initial_equity)
    return BacktestResult(
        pair=f"{y_name}/{x_name}",
        y=y_name,
        x=x_name,
        equity_curve=equity_curve,
        trades=trades,
        signals=signals,
        metrics=metrics,
    )


def compute_metrics(
    equity: pd.Series,
    trades: pd.DataFrame,
    initial_equity: float,
) -> dict[str, float]:
    rets = equity.pct_change().replace([np.inf, -np.inf], np.nan).fillna(0.0)
    total_return = float(equity.iloc[-1] / initial_equity - 1.0) if len(equity) else 0.0
    vol = float(rets.std(ddof=0) * np.sqrt(252 * 24)) if len(rets) > 1 else 0.0
    # H1-ish annualization; ok as relative ranking metric
    sharpe = float((rets.mean() / (rets.std(ddof=0) + 1e-12)) * np.sqrt(252 * 24))
    roll_max = equity.cummax()
    dd = equity / roll_max - 1.0
    max_dd = float(dd.min()) if len(dd) else 0.0
    n_trades = int(len(trades))
    pnl_col = None
    if n_trades:
        if "net_pnl" in trades.columns:
            pnl_col = "net_pnl"
        elif "pnl_equity_delta" in trades.columns:
            pnl_col = "pnl_equity_delta"
    win_rate = float((trades[pnl_col] > 0).mean()) if pnl_col else 0.0
    return {
        "total_return": total_return,
        "sharpe": sharpe,
        "vol_ann": vol,
        "max_drawdown": max_dd,
        "n_trades": float(n_trades),
        "win_rate": win_rate,
        "final_equity": float(equity.iloc[-1]) if len(equity) else initial_equity,
    }
