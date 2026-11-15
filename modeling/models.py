"""CPI forecasting models: ARIMA, Linear Regression, Moving Average."""

import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.arima.model import ARIMA

from modeling import config

ALPHA = 1 - config.INTERVAL_LEVEL


@dataclass
class ForecastResult:
    model: str
    forecast: pd.Series
    lower: pd.Series
    upper: pd.Series
    params: dict = field(default_factory=dict)
    candidates: pd.DataFrame = field(default_factory=pd.DataFrame)
    fitted: object = None


def make_result(model, train, forecast, lower, upper, **extra):
    first_month = train.index[-1] + pd.offsets.MonthBegin(1)
    dates = pd.date_range(first_month, periods=len(forecast), freq="MS")
    return ForecastResult(
        model=model,
        forecast=pd.Series(np.asarray(forecast, dtype=float), index=dates),
        lower=pd.Series(np.asarray(lower, dtype=float), index=dates),
        upper=pd.Series(np.asarray(upper, dtype=float), index=dates),
        **extra,
    )


def try_arima(train, order, seasonal_order):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            fitted = ARIMA(train, order=order, seasonal_order=seasonal_order, trend="t").fit()
        except (ValueError, np.linalg.LinAlgError):
            return None, False
    converged = not any(issubclass(w.category, ConvergenceWarning) for w in caught)
    return fitted, converged


def choose_arima(table):
    usable = table[table["converged"] & table["aic"].notna()]
    if usable.empty:
        raise RuntimeError("No candidate model converged")
    best_aic = usable["aic"].min()
    close_to_best = usable[usable["aic"] <= best_aic + config.AIC_TOLERANCE]
    simplest = close_to_best.sort_values(["n_params", "aic"])
    return simplest.index[0]


def fit_arima(train, horizon=config.HORIZON):
    rows = []
    fitted_models = []
    for p in config.ARIMA_P_VALUES:
        for q in config.ARIMA_Q_VALUES:
            for seasonal_order in config.ARIMA_SEASONAL_CANDIDATES:
                order = (p, config.ARIMA_D, q)
                fitted, converged = try_arima(train, order, seasonal_order)
                fitted_models.append(fitted)
                rows.append({
                    "order": order,
                    "seasonal_order": seasonal_order,
                    "aic": fitted.aic if fitted is not None else np.nan,
                    "n_params": len(fitted.params) if fitted is not None else np.nan,
                    "converged": converged,
                })

    table = pd.DataFrame(rows)
    best = choose_arima(table)
    table["delta_aic"] = table["aic"] - table.loc[table["converged"], "aic"].min()
    table["selected"] = table.index == best

    model = fitted_models[best]
    prediction = model.get_forecast(horizon)
    interval = prediction.conf_int(alpha=ALPHA)

    return make_result(
        "ARIMA", train,
        forecast=prediction.predicted_mean,
        lower=interval.iloc[:, 0],
        upper=interval.iloc[:, 1],
        params={
            "order": rows[best]["order"],
            "seasonal_order": rows[best]["seasonal_order"],
            "aic": model.aic,
            "drift_per_month": float(model.params.iloc[0]),
        },
        candidates=table.sort_values("aic").reset_index(drop=True),
        fitted=model,
    )


def fit_linear_regression(train, horizon=config.HORIZON):
    n = len(train)
    past_t = sm.add_constant(np.arange(1, n + 1))
    future_t = sm.add_constant(np.arange(n + 1, n + horizon + 1))

    model = sm.OLS(train.values, past_t).fit()
    prediction = model.get_prediction(future_t).summary_frame(alpha=ALPHA)
    intercept, slope = model.params

    return make_result(
        "Linear Regression", train,
        forecast=prediction["mean"],
        lower=prediction["obs_ci_lower"],
        upper=prediction["obs_ci_upper"],
        params={"intercept": intercept, "slope_per_month": slope, "r_squared": model.rsquared},
        fitted=model,
    )


def choose_ma_window(train):
    before_validation = train.iloc[: -config.VALIDATION_MONTHS]
    validation = train.iloc[-config.VALIDATION_MONTHS:]

    rows = []
    for k in config.MA_WINDOWS:
        level = before_validation.iloc[-k:].mean()
        rmse = np.sqrt(np.mean((validation.values - level) ** 2))
        rows.append({"k": k, "validation_rmse": rmse})

    candidates = pd.DataFrame(rows).sort_values("validation_rmse").reset_index(drop=True)
    best_k = int(candidates.loc[0, "k"])
    return best_k, candidates


def ma_errors(series, k, horizon):
    values = series.values
    errors = {h: [] for h in range(1, horizon + 1)}
    for origin in range(k - 1, len(values) - 1):
        level = values[origin - k + 1: origin + 1].mean()
        for h in range(1, horizon + 1):
            if origin + h < len(values):
                errors[h].append(values[origin + h] - level)
    return errors


def fit_moving_average(train, horizon=config.HORIZON):
    k, candidates = choose_ma_window(train)
    level = train.iloc[-k:].mean()
    errors = ma_errors(train, k, horizon)

    lower, upper = [], []
    for h in range(1, horizon + 1):
        lower.append(level + np.quantile(errors[h], ALPHA / 2))
        upper.append(level + np.quantile(errors[h], 1 - ALPHA / 2))

    return make_result(
        "Moving Average", train,
        forecast=[level] * horizon,
        lower=lower,
        upper=upper,
        params={"k": k, "level": level},
        candidates=candidates,
    )


MODELS = {
    "ARIMA": fit_arima,
    "Linear Regression": fit_linear_regression,
    "Moving Average": fit_moving_average,
}


def fit_all(train, horizon=config.HORIZON, models=None):
    names = models or list(MODELS)
    return {name: MODELS[name](train, horizon) for name in names}
