import pytest

from cta.live.book import load_top_pairs
from cta.live.reconcile import Action, reconcile
from cta.live.risk import LotPlan, plan_lots, round_lots
from cta.data.mt5_loader import SymbolSpec


def test_reconcile_action_table():
    assert reconcile(0, 1).action == Action.OPEN
    assert reconcile(0, -1).action == Action.OPEN
    assert reconcile(1, 1).action == Action.HOLD
    assert reconcile(-1, -1).action == Action.HOLD
    assert reconcile(1, 0).action == Action.CLOSE
    assert reconcile(-1, 0).action == Action.CLOSE
    assert reconcile(1, -1).action == Action.FLIP
    assert reconcile(-1, 1).action == Action.FLIP


def test_load_top_pairs_from_ranking():
    pairs = load_top_pairs("outputs/H1/ranking.csv", top_n=3, magic_base=260725)
    assert len(pairs) == 3
    assert pairs[0].magic == 260725
    assert pairs[1].magic == 260726
    assert "/" in pairs[0].key


def test_round_and_plan_lots():
    import numpy as np
    import pandas as pd

    spec = SymbolSpec(
        name="EURUSD",
        point=0.00001,
        digits=5,
        trade_contract_size=100000.0,
        volume_min=0.01,
        volume_step=0.01,
        currency_profit="USD",
        trade_tick_size=0.00001,
        trade_tick_value=1.0,
    )
    assert round_lots(0.004, spec) == 0.0
    assert round_lots(0.019, spec) == pytest.approx(0.01)

    rng = np.random.default_rng(2)
    prices = pd.Series(1.10 + np.cumsum(rng.normal(0, 0.0002, 120)))
    plan = plan_lots(
        equity=100000,
        risk_per_trade=0.01,
        top_n=3,
        beta=1.2,
        y_spec=spec,
        x_spec=spec,
        y_prices=prices,
        x_prices=prices,
        max_lots_per_leg=5.0,
        vol_window=60,
    )
    assert isinstance(plan, LotPlan)
    assert plan.y_lots >= 0
    assert plan.x_lots >= 0
    assert plan.y_lots <= 5.0
    assert plan.risk_cash > 0
