from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class KalmanHedgeResult:
    beta: pd.Series
    alpha: pd.Series
    spread: pd.Series
    e: pd.Series
    q: pd.Series


def kalman_hedge_ratio(
    y: pd.Series,
    x: pd.Series,
    delta: float = 1e-4,
    ve: float = 1e-3,
    p0: float = 1.0,
) -> KalmanHedgeResult:
    """
    Online Kalman estimate of y_t = beta_t * x_t + alpha_t + e_t.

    State theta_t = [beta_t, alpha_t]^T follows a random walk with
    process covariance Q = delta / (1 - delta) * I (Ernie Chan style).
    """
    y = y.astype(float).copy()
    x = x.astype(float).copy()
    y, x = y.align(x, join="inner")
    n = len(y)
    if n == 0:
        raise ValueError("Empty series for Kalman hedge")

    # Process noise: larger delta => faster adapting hedge ratio
    rwt = delta / (1.0 - delta) if delta < 1.0 else delta
    q_mat = rwt * np.eye(2)
    r = float(ve)

    theta = np.zeros(2)
    p = np.eye(2) * float(p0)

    beta = np.empty(n)
    alpha = np.empty(n)
    spread = np.empty(n)
    innov = np.empty(n)
    innov_var = np.empty(n)

    y_arr = y.to_numpy()
    x_arr = x.to_numpy()

    # OLS warm-start so intercept/slope are identifiable from the first window
    warm = min(50, n)
    x0 = x_arr[:warm]
    y0 = y_arr[:warm]
    x_des = np.column_stack([x0, np.ones(warm)])
    theta, _, _, _ = np.linalg.lstsq(x_des, y0, rcond=None)

    for t in range(n):
        # Predict
        p = p + q_mat
        h = np.array([x_arr[t], 1.0])
        pred = float(h @ theta)
        e = float(y_arr[t] - pred)
        s = float(h @ p @ h + r)
        k = (p @ h) / s
        theta = theta + k * e
        p = (np.eye(2) - np.outer(k, h)) @ p

        beta[t] = theta[0]
        alpha[t] = theta[1]
        # Use filtered state residual (post-update observation residual)
        spread[t] = float(y_arr[t] - (theta[0] * x_arr[t] + theta[1]))
        innov[t] = e
        innov_var[t] = s

    idx = y.index
    return KalmanHedgeResult(
        beta=pd.Series(beta, index=idx, name="beta"),
        alpha=pd.Series(alpha, index=idx, name="alpha"),
        spread=pd.Series(spread, index=idx, name="spread"),
        e=pd.Series(innov, index=idx, name="innovation"),
        q=pd.Series(innov_var, index=idx, name="innovation_var"),
    )
