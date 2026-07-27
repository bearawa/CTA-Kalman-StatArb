from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from cta.backtest.engine import BacktestConfig, BacktestResult, compute_metrics
from cta.data.mt5_loader import SymbolSpec
from cta.live.risk import plan_lots
from cta.strategy.pairs_mean_reversion import SignalConfig, generate_signals


def _fill_price(mid: float, spread_points: float, point: float, side: str) -> float:
    """ask = mid, bid = mid - spread*point (plan convention)."""
    width = max(0.0, float(spread_points)) * float(point or 0.0)
    if side == "buy":
        return float(mid)
    return float(mid) - width


def cash_move(lots: float, side: str, entry: float, exit_: float, spec: SymbolSpec) -> float:
    direction = 1.0 if side == "buy" else -1.0
    move = (float(exit_) - float(entry)) * direction
    tick_size = spec.trade_tick_size or spec.point or 1e-5
    tick_value = spec.trade_tick_value
    if tick_value and tick_size:
        return float(lots) * (move / tick_size) * tick_value
    return float(lots) * move * float(spec.trade_contract_size or 1.0)


def spread_cash_cost(
    lots: float,
    spread_points: float,
    spec: SymbolSpec,
    slippage_points: float = 0.0,
) -> float:
    pts = max(0.0, float(spread_points)) + max(0.0, float(slippage_points))
    tick_size = spec.trade_tick_size or spec.point or 1e-5
    tick_value = spec.trade_tick_value
    price_width = pts * float(spec.point or tick_size)
    if tick_value and tick_size:
        return float(lots) * (price_width / tick_size) * tick_value
    return float(lots) * price_width * float(spec.trade_contract_size or 1.0)


@dataclass
class _OpenTrade:
    trade_id: int
    side: float
    entry_i: int
    entry_time: pd.Timestamp
    y_lots: float
    x_lots: float
    y_side: str
    x_side: str
    y_entry: float
    x_entry: float
    beta: float
    entry_z: float
    open_spread_cost: float
    open_commission: float
    risk_cash: float = 0.0
    y_dollar_vol: float = 0.0
    x_dollar_vol: float = 0.0


def run_mt5_backtest(
    pair_bars: pd.DataFrame,
    y_name: str,
    x_name: str,
    y_spec: SymbolSpec,
    x_spec: SymbolSpec,
    signal_cfg: SignalConfig,
    bt_cfg: BacktestConfig,
    kalman_delta: float = 1e-4,
    kalman_ve: float = 1e-3,
    kalman_p0: float = 1.0,
) -> BacktestResult:
    """
    Signal at bar t executes at bar t+1 open with ask/bid from bar.spread.
    Spread is embedded in fill prices; commission deducted in cash.
    """
    signals = generate_signals(
        pair_bars["y_close"],
        pair_bars["x_close"],
        signal_cfg,
        kalman_delta=kalman_delta,
        kalman_ve=kalman_ve,
        kalman_p0=kalman_p0,
    )
    bars = pair_bars.reindex(signals.index)
    pos = signals["position"].astype(float)
    beta_s = signals["beta"].astype(float)
    z_s = signals["zscore"].astype(float)

    equity = float(bt_cfg.initial_equity)
    eq_path = np.full(len(signals), equity, dtype=float)
    trades: list[dict] = []
    fills: list[dict] = []
    open_tr: _OpenTrade | None = None
    trade_id = 0
    total_spread_cost = 0.0
    total_commission = 0.0
    turnover = 0.0

    def _leg_sides(spread_side: float) -> tuple[str, str]:
        if spread_side > 0:
            return "buy", "sell"
        return "sell", "buy"

    def _exec_prices(i: int, y_side: str, x_side: str) -> tuple[float, float, float, float]:
        y_mid = float(bars["y_open"].iloc[i])
        x_mid = float(bars["x_open"].iloc[i])
        y_sp = float(bars["y_spread"].iloc[i] or 0.0) if bt_cfg.use_bar_spread else 0.0
        x_sp = float(bars["x_spread"].iloc[i] or 0.0) if bt_cfg.use_bar_spread else 0.0
        return (
            _fill_price(y_mid, y_sp, y_spec.point, y_side),
            _fill_price(x_mid, x_sp, x_spec.point, x_side),
            y_sp,
            x_sp,
        )

    def _close_open(i: int, exit_z: float) -> None:
        nonlocal equity, open_tr, total_spread_cost, total_commission, turnover
        if open_tr is None:
            return
        y_side_close = "sell" if open_tr.y_side == "buy" else "buy"
        x_side_close = "sell" if open_tr.x_side == "buy" else "buy"
        y_exit, x_exit, y_sp, x_sp = _exec_prices(i, y_side_close, x_side_close)

        gross = cash_move(open_tr.y_lots, open_tr.y_side, open_tr.y_entry, y_exit, y_spec)
        gross += cash_move(open_tr.x_lots, open_tr.x_side, open_tr.x_entry, x_exit, x_spec)

        close_spread = 0.0
        if bt_cfg.use_bar_spread:
            close_spread += spread_cash_cost(
                open_tr.y_lots, y_sp, y_spec, bt_cfg.slippage_points
            )
            close_spread += spread_cash_cost(
                open_tr.x_lots, x_sp, x_spec, bt_cfg.slippage_points
            )
        close_comm = (open_tr.y_lots + open_tr.x_lots) * float(bt_cfg.commission_per_lot)

        # Price path already includes bid/ask; commission is cash; informational spread_cost
        equity += gross - close_comm
        total_spread_cost += close_spread
        total_commission += close_comm
        turnover += open_tr.y_lots + open_tr.x_lots

        spread_cost = open_tr.open_spread_cost + close_spread
        commission = open_tr.open_commission + close_comm
        net_pnl = gross - commission  # bid/ask effect already in gross
        # Also attribute open commission already taken
        net_pnl -= open_tr.open_commission

        t = signals.index[i]
        for leg, side, lots, px, sp in (
            ("y", y_side_close, open_tr.y_lots, y_exit, y_sp),
            ("x", x_side_close, open_tr.x_lots, x_exit, x_sp),
        ):
            fills.append(
                {
                    "trade_id": open_tr.trade_id,
                    "time": t,
                    "action": "close",
                    "leg": leg,
                    "symbol": y_name if leg == "y" else x_name,
                    "side": side,
                    "lots": lots,
                    "price": px,
                    "spread_points": sp,
                }
            )

        trades.append(
            {
                "trade_id": open_tr.trade_id,
                "pair": f"{y_name}/{x_name}",
                "side": open_tr.side,
                "entry_time": open_tr.entry_time,
                "exit_time": t,
                "bars_held": int(i - open_tr.entry_i),
                "y_lots": open_tr.y_lots,
                "x_lots": open_tr.x_lots,
                "y_side": open_tr.y_side,
                "x_side": open_tr.x_side,
                "y_entry": open_tr.y_entry,
                "x_entry": open_tr.x_entry,
                "y_exit": y_exit,
                "x_exit": x_exit,
                "beta_at_entry": open_tr.beta,
                "entry_z": open_tr.entry_z,
                "exit_z": float(exit_z) if np.isfinite(exit_z) else None,
                "risk_cash": open_tr.risk_cash,
                "y_dollar_vol": open_tr.y_dollar_vol,
                "x_dollar_vol": open_tr.x_dollar_vol,
                "spread_cost": spread_cost,
                "commission": commission,
                "gross_pnl": gross,
                "net_pnl": net_pnl,
                "equity_after": equity,
                "pnl_equity_delta": net_pnl,
            }
        )
        open_tr = None

    def _open_new(i: int, side: float, decision_z: float) -> None:
        nonlocal equity, open_tr, trade_id, total_spread_cost, total_commission, turnover
        vol = float(
            signals["spread"]
            .iloc[max(0, i - signal_cfg.z_window) : i + 1]
            .std(ddof=0)
            or 1e-4
        )
        w = max(5, int(signal_cfg.z_window))
        y_hist = bars["y_close"].iloc[max(0, i - w) : i + 1]
        x_hist = bars["x_close"].iloc[max(0, i - w) : i + 1]
        lots = plan_lots(
            equity=equity,
            risk_per_trade=bt_cfg.risk_per_trade,
            top_n=max(1, bt_cfg.top_n_risk_split),
            beta=float(beta_s.iloc[i]),
            y_spec=y_spec,
            x_spec=x_spec,
            spread_vol=vol if vol > 0 else 1e-4,
            max_lots_per_leg=bt_cfg.max_lots_per_leg,
            y_prices=y_hist,
            x_prices=x_hist,
            vol_window=w,
        )
        if lots.y_lots <= 0 or lots.x_lots <= 0:
            return

        y_side, x_side = _leg_sides(side)
        y_entry, x_entry, y_sp, x_sp = _exec_prices(i, y_side, x_side)
        open_spread = 0.0
        if bt_cfg.use_bar_spread:
            open_spread += spread_cash_cost(
                lots.y_lots, y_sp, y_spec, bt_cfg.slippage_points
            )
            open_spread += spread_cash_cost(
                lots.x_lots, x_sp, x_spec, bt_cfg.slippage_points
            )
        open_comm = (lots.y_lots + lots.x_lots) * float(bt_cfg.commission_per_lot)
        equity -= open_comm
        total_spread_cost += open_spread
        total_commission += open_comm
        turnover += lots.y_lots + lots.x_lots

        trade_id += 1
        t = signals.index[i]
        for leg, sde, lt, px, sp in (
            ("y", y_side, lots.y_lots, y_entry, y_sp),
            ("x", x_side, lots.x_lots, x_entry, x_sp),
        ):
            fills.append(
                {
                    "trade_id": trade_id,
                    "time": t,
                    "action": "open",
                    "leg": leg,
                    "symbol": y_name if leg == "y" else x_name,
                    "side": sde,
                    "lots": lt,
                    "price": px,
                    "spread_points": sp,
                }
            )

        open_tr = _OpenTrade(
            trade_id=trade_id,
            side=float(side),
            entry_i=i,
            entry_time=t,
            y_lots=lots.y_lots,
            x_lots=lots.x_lots,
            y_side=y_side,
            x_side=x_side,
            y_entry=y_entry,
            x_entry=x_entry,
            beta=float(beta_s.iloc[i]),
            entry_z=float(decision_z) if np.isfinite(decision_z) else 0.0,
            open_spread_cost=open_spread,
            open_commission=open_comm,
            risk_cash=lots.risk_cash,
            y_dollar_vol=lots.y_dollar_vol,
            x_dollar_vol=lots.x_dollar_vol,
        )

    for i in range(len(signals)):
        if i > 0:
            target = float(pos.iloc[i - 1])
            cur_side = open_tr.side if open_tr else 0.0
            if target != cur_side:
                if open_tr is not None:
                    _close_open(i, float(z_s.iloc[i - 1]))
                if target != 0.0:
                    _open_new(i, target, float(z_s.iloc[i - 1]))
        eq_path[i] = equity

    if open_tr is not None and len(signals) > 0:
        _close_open(len(signals) - 1, float(z_s.iloc[-1]))
        eq_path[-1] = equity

    equity_curve = pd.Series(eq_path, index=signals.index, name="equity")
    trades_df = pd.DataFrame(trades)
    fills_df = pd.DataFrame(fills)
    metrics = compute_metrics(equity_curve, trades_df, bt_cfg.initial_equity)
    if not trades_df.empty and "net_pnl" in trades_df.columns:
        metrics["win_rate"] = float((trades_df["net_pnl"] > 0).mean())
        metrics["n_trades"] = float(len(trades_df))
        metrics["avg_trade_pnl"] = float(trades_df["net_pnl"].mean())
    metrics["avg_spread_cost"] = float(
        trades_df["spread_cost"].mean() if not trades_df.empty else 0.0
    )
    metrics["total_spread_cost"] = float(total_spread_cost)
    metrics["total_commission"] = float(total_commission)
    metrics["turnover_lots"] = float(turnover)

    return BacktestResult(
        pair=f"{y_name}/{x_name}",
        y=y_name,
        x=x_name,
        equity_curve=equity_curve,
        trades=trades_df,
        signals=signals,
        metrics=metrics,
        fills=fills_df,
    )
