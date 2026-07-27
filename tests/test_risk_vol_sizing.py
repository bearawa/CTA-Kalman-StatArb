import numpy as np
import pandas as pd

from cta.data.mt5_loader import SymbolSpec
from cta.live.risk import dollar_vol_per_lot, plan_lots


def _fx_spec(name: str = "EURUSD") -> SymbolSpec:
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


def _xau_spec() -> SymbolSpec:
    # ~$0.1 per 0.01 price move per lot (typical XAUUSD CFD scaling)
    return SymbolSpec(
        name="XAUUSD",
        point=0.01,
        digits=2,
        trade_contract_size=100.0,
        volume_min=0.01,
        volume_step=0.01,
        currency_profit="USD",
        trade_tick_size=0.01,
        trade_tick_value=1.0,
    )


def test_high_vol_gets_smaller_lots_than_low_vol():
    rng = np.random.default_rng(0)
    n = 200
    # Low price-diff vol FX
    fx = pd.Series(1.10 + np.cumsum(rng.normal(0, 0.00015, n)))
    # High price-diff vol metal
    xau = pd.Series(1900.0 + np.cumsum(rng.normal(0, 2.5, n)))

    fx_spec = _fx_spec()
    xau_spec = _xau_spec()

    dv_fx = dollar_vol_per_lot(fx, fx_spec, window=60)
    dv_xau = dollar_vol_per_lot(xau, xau_spec, window=60)
    assert dv_xau > dv_fx * 5

    # Same risk budget: gold/gold vs eurusd/eurusd style
    gold_plan = plan_lots(
        equity=100000,
        risk_per_trade=0.01,
        top_n=1,
        beta=1.0,
        y_spec=xau_spec,
        x_spec=xau_spec,
        y_prices=xau,
        x_prices=xau,
        max_lots_per_leg=5.0,
        vol_window=60,
    )
    fx_plan = plan_lots(
        equity=100000,
        risk_per_trade=0.01,
        top_n=1,
        beta=1.0,
        y_spec=fx_spec,
        x_spec=fx_spec,
        y_prices=fx,
        x_prices=fx,
        max_lots_per_leg=5.0,
        vol_window=60,
    )
    assert gold_plan.y_lots < fx_plan.y_lots
    assert gold_plan.y_lots > 0
    assert fx_plan.y_lots > gold_plan.y_lots
    assert gold_plan.risk_cash == fx_plan.risk_cash
    # Same risk cash ⇒ higher dollar-vol metal uses fewer lots
    assert gold_plan.y_dollar_vol > fx_plan.y_dollar_vol


def test_trades_not_clamped_to_one_when_max_raised():
    rng = np.random.default_rng(1)
    n = 200
    fx = pd.Series(1.10 + np.cumsum(rng.normal(0, 0.0001, n)))
    spec = _fx_spec()
    plan = plan_lots(
        equity=100000,
        risk_per_trade=0.02,
        top_n=1,
        beta=1.0,
        y_spec=spec,
        x_spec=spec,
        y_prices=fx,
        x_prices=fx,
        max_lots_per_leg=5.0,
        vol_window=60,
    )
    assert plan.y_lots > 0
    assert plan.y_lots <= 5.0
    assert plan.y_dollar_vol > 0
    assert plan.x_dollar_vol > 0
