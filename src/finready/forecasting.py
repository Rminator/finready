"""Rolling-origin one-step revenue forecasting on what an analyst could see at forecast time.

Two outcome views:
  * "gl":   monthly revenue from GL entries posted by the close deadline of the origin month
            (late postings are invisible at forecast time).
  * "mart": the reporting mart's revenue series (reflects data defects and definition drift,
            but not posting lateness).
Errors are measured against clean ground-truth revenue, never against the corrupted series.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from .generator import REV_ACCTS, Ledger, revenue_series

MODELS = ["ets", "snaive", "ols"]
N_ORIGINS = 8  # last 8 months are forecast targets; need >= 24 months of history


def visible_gl_series(L: Ledger, origin: int) -> np.ndarray:
    cal = L.calendar
    asof = cal["close_deadline"].iloc[origin]
    g = L.gl[L.gl["account_id"].isin(REV_ACCTS) & (L.gl["posting_date"] <= asof)]
    s = g.groupby("period")["amount"].sum().reindex(cal["period"].iloc[: origin + 1]).fillna(0.0)
    return s.to_numpy(float)


def mart_series(L: Ledger, origin: int) -> np.ndarray:
    m = L.mart[L.mart["metric"] == "revenue"].set_index("period")["value"]
    return m.reindex(L.calendar["period"].iloc[: origin + 1]).fillna(0.0).to_numpy(float)


def forecast_next(y: np.ndarray, model: str) -> float:
    n = len(y)
    if model == "snaive":
        return float(y[n - 12])
    if model == "ols":
        t = np.arange(n)
        X = np.column_stack([np.ones(n), t, np.sin(2 * np.pi * t / 12), np.cos(2 * np.pi * t / 12)])
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        tn = n
        xn = np.array([1, tn, np.sin(2 * np.pi * tn / 12), np.cos(2 * np.pi * tn / 12)])
        return float(xn @ beta)
    if model == "ets":
        from statsmodels.tsa.holtwinters import ExponentialSmoothing
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = ExponentialSmoothing(y, trend="add", damped_trend=True, seasonal="add",
                                       seasonal_periods=12, initialization_method="estimated").fit()
            return float(fit.forecast(1)[0])
    raise ValueError(model)


def smape(f: float, a: float) -> float:
    d = abs(f) + abs(a)
    return 0.0 if d == 0 else 2 * abs(f - a) / d


def evaluate(L: Ledger, truth: pd.Series, models=MODELS) -> pd.DataFrame:
    """Rows: view x model with mean sMAPE over the rolling origins."""
    n = len(L.calendar)
    origins = range(n - N_ORIGINS - 1, n - 1)
    t = truth.to_numpy(float)
    rows = []
    for view, fn in (("gl", visible_gl_series), ("mart", mart_series)):
        for model in models:
            errs = []
            for o in origins:
                y = fn(L, o)
                f = forecast_next(y, model)
                errs.append(smape(f, t[o + 1]))
            rows.append({"view": view, "model": model, "smape": float(np.mean(errs))})
    return pd.DataFrame(rows)
