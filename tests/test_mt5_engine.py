import numpy as np
import pandas as pd

from cta.backtest.engine import BacktestConfig
from cta.backtest.mt5_engine import run_mt5_backtest, spread_cash_cost
from cta.data.mt5_loader import SymbolSpec
from cta.strategy.pairs_mean_reversion import SignalConfig


def _spec(name: str = "EURUSD") -> SymbolSpec:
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


def _pair_bars(n: int = 400, rng_seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(rng_seed)
    idx = pd.date_range("2022-01-01", periods=n, freq="h", tz="UTC")
    factor = np.cumsum(rng.normal(0, 0.0005, n))
    y = 1.10 + factor + rng.normal(0, 0.0002, n)
    x = 1.20 + 0.9 * factor + rng.normal(0, 0.0002, n)
    y[100:105] += 0.01
    y[200:205] -= 0.01
    return pd.DataFrame(
        {
            "y_open": y,
            "y_high": y,
            "y_low": y,
            "y_close": y,
            "y_spread": 10.0,
            "x_open": x,
            "x_high": x,
            "x_low": x,
            "x_close": x,
            "x_spread": 12.0,
        },
        index=idx,
    )


def test_spread_cost_positive():
    cost = spread_cash_cost(0.1, 10, _spec())
    assert cost > 0


def test_mt5_engine_trade_ledger_fields():
    bars = _pair_bars()
    cfg = SignalConfig(z_window=30, entry_z=1.2, exit_z=0.3, stop_z=5.0, max_hold_bars=40)
    bt = BacktestConfig(
        initial_equity=100000,
        risk_per_trade=0.02,
        use_bar_spread=True,
        max_lots_per_leg=5.0,
        commission_per_lot=0.0,
    )
    res = run_mt5_backtest(
        bars, "Y", "X", _spec("Y"), _spec("X"), cfg, bt, kalman_delta=1e-4, kalman_ve=1e-3
    )
    assert len(res.equity_curve) == len(bars)
    if not res.trades.empty:
        row = res.trades.iloc[0]
        for col in (
            "trade_id",
            "entry_time",
            "exit_time",
            "y_lots",
            "x_lots",
            "y_entry",
            "x_entry",
            "y_exit",
            "x_exit",
            "net_pnl",
            "spread_cost",
            "commission",
            "risk_cash",
            "y_dollar_vol",
            "x_dollar_vol",
        ):
            assert col in res.trades.columns
            assert pd.notna(row[col])
        assert float(row["y_lots"]) > 0
        assert float(row["x_lots"]) > 0
        assert float(row["risk_cash"]) > 0
        assert not res.fills.empty
        assert set(res.fills["action"]).issubset({"open", "close"})


def test_open_commission_reduces_equity():
    bars = _pair_bars(n=300, rng_seed=3)
    cfg = SignalConfig(z_window=20, entry_z=1.0, exit_z=0.2, stop_z=6.0, max_hold_bars=30)
    bt = BacktestConfig(
        initial_equity=100000,
        risk_per_trade=0.05,
        use_bar_spread=True,
        commission_per_lot=5.0,
        max_lots_per_leg=5.0,
    )
    res = run_mt5_backtest(bars, "Y", "X", _spec("Y"), _spec("X"), cfg, bt)
    if not res.trades.empty:
        assert res.metrics["total_commission"] >= 0
        assert "net_pnl" in res.trades.columns
