from cta.research.autotune import ParamSet, apply_params_to_strategy, expand_grid, time_split
import pandas as pd


def test_expand_grid_and_apply_params():
    grid = expand_grid(
        {
            "entry_z": [1.5, 2.0],
            "exit_z": [0.5],
            "z_window": [40, 60],
            "stop_z": [4.0],
            "kalman_delta": [1e-4],
        }
    )
    assert len(grid) == 4
    assert isinstance(grid[0], ParamSet)

    strategy = {
        "signals": {
            "z_window": 60,
            "entry_z": 2.0,
            "exit_z": 0.5,
            "stop_z": 4.0,
            "max_hold_bars": 120,
        },
        "kalman": {"delta": 1e-4, "ve": 1e-3, "p0": 1.0},
        "backtest": {},
    }
    tuned = apply_params_to_strategy(strategy, {"entry_z": 1.5, "kalman_delta": 1e-5})
    assert tuned["signals"]["entry_z"] == 1.5
    assert strategy["signals"]["entry_z"] == 2.0  # original untouched
    assert tuned["kalman"]["delta"] == 1e-5


def test_time_split():
    df = pd.DataFrame({"a": range(100)})
    train, test = time_split(df, 0.7)
    assert len(train) == 70
    assert len(test) == 30
    assert train.index[-1] < test.index[0] or train.iloc[-1]["a"] < test.iloc[0]["a"]
