import numpy as np
import pandas as pd

from cta.models.kalman import kalman_hedge_ratio


def test_kalman_tracks_linear_relation():
    n = 800
    rng = np.random.default_rng(0)
    # Centered regressor improves beta/alpha separability
    x = pd.Series(np.cumsum(rng.normal(0, 0.01, n)), name="x")
    true_beta, true_alpha = 1.5, -0.2
    y = true_beta * x + true_alpha + rng.normal(0, 0.05, n)
    y = pd.Series(y, index=x.index, name="y")

    res = kalman_hedge_ratio(y, x, delta=1e-5, ve=0.05**2, p0=1.0)
    fitted = res.beta * x + res.alpha
    rmse = float(np.sqrt(np.mean((fitted - y.to_numpy()) ** 2)))
    assert abs(res.beta.iloc[-100:].mean() - true_beta) < 0.12
    assert abs(res.alpha.iloc[-100:].mean() - true_alpha) < 0.2
    assert rmse < 0.1
    assert res.spread.std() < 0.2
