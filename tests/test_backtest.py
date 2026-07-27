from cta.backtest.engine import BacktestConfig, run_backtest
from cta.data.mt5_loader import synthetic_panel
from cta.strategy.pairs_mean_reversion import SignalConfig, generate_signals


def test_generate_signals_and_backtest():
    panel = synthetic_panel(["Y", "X"], n=2000, seed=7)
    cfg = SignalConfig(z_window=40, entry_z=1.5, exit_z=0.3, stop_z=5.0, max_hold_bars=80)
    sig = generate_signals(panel["Y"], panel["X"], cfg)
    assert "position" in sig.columns
    assert sig["position"].abs().max() <= 1.0

    res = run_backtest(
        panel["Y"],
        panel["X"],
        "Y",
        "X",
        signal_cfg=cfg,
        bt_cfg=BacktestConfig(initial_equity=100000, risk_per_trade=0.01),
    )
    assert len(res.equity_curve) == len(sig)
    assert "sharpe" in res.metrics
    assert res.metrics["final_equity"] > 0
