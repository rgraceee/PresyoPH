"""Scoring and model selection for the CPI forecasts."""

import numpy as np
import pandas as pd

from modeling import config
from modeling.derive import derive_all, derive_intervals
from modeling.models import fit_all


def mae(actual, forecast):
    return float(np.mean(np.abs(actual - forecast)))


def rmse(actual, forecast):
    return float(np.sqrt(np.mean((actual - forecast) ** 2)))


def mape(actual, forecast):
    if (actual == 0).any():
        return np.nan
    return float(np.mean(np.abs((actual - forecast) / actual)) * 100)


METRIC_FUNCTIONS = {"MAE": mae, "RMSE": rmse, "MAPE": mape}


def score(actual, forecast):
    actual, forecast = actual.align(forecast, join="inner")
    scores = {}
    for name, metric in METRIC_FUNCTIONS.items():
        scores[name] = metric(actual, forecast)
    scores["n_months"] = len(actual)
    return scores


def prediction_rows(history, result):
    values = derive_all(history, result.forecast)
    bounds = derive_intervals(history, result.lower, result.upper)
    bounds["cpi_lower"] = result.lower
    bounds["cpi_upper"] = result.upper

    frames = []
    for variable in config.VARIABLES:
        frames.append(pd.DataFrame({
            "date": result.forecast.index,
            "variable": variable,
            "forecast": values[variable].values,
            "lower": bounds[f"{variable}_lower"].values,
            "upper": bounds[f"{variable}_upper"].values,
            "model": result.model,
            "step": range(1, len(result.forecast) + 1),
        }))
    return pd.concat(frames, ignore_index=True)


def forecast_from(cpi, origin, horizon=config.HORIZON, models=None):
    history = cpi[:origin]
    results = fit_all(history, horizon=horizon, models=models)

    frames = []
    for result in results.values():
        frames.append(prediction_rows(history, result))

    predictions = pd.concat(frames, ignore_index=True)
    predictions.insert(0, "origin", pd.Timestamp(origin))
    return results, predictions


def attach_actuals(predictions, actuals):
    frames = []
    for variable, series in actuals.items():
        frames.append(pd.DataFrame({"variable": variable, "date": series.index, "actual": series.values}))
    actual_values = pd.concat(frames, ignore_index=True)

    merged = predictions.merge(actual_values, on=["variable", "date"], how="left")
    merged["error"] = merged["actual"] - merged["forecast"]
    return merged


def metrics_table(predictions, start=None, end=None):
    rows = predictions.dropna(subset=["actual"])
    if start is not None:
        rows = rows[rows["date"] >= pd.Timestamp(start)]
    if end is not None:
        rows = rows[rows["date"] <= pd.Timestamp(end)]

    records = []
    for (model, variable), group in rows.groupby(["model", "variable"], sort=False):
        group = group.set_index("date")
        scores = score(group["actual"], group["forecast"])
        records.append({"model": model, "variable": variable, **scores})
    return pd.DataFrame(records)


def eligible_models():
    return list(config.PROPOSAL_MODELS)


def select_model(metrics, variable=config.SELECTION_VARIABLE, models=None):
    models = models or eligible_models()
    table = metrics[(metrics["variable"] == variable) & (metrics["model"].isin(models))]
    table = table.set_index("model")[config.METRICS]

    best_per_metric = {}
    for metric in config.METRICS:
        best_per_metric[metric] = table[metric].idxmin()

    wins = pd.Series(0, index=table.index)
    for model in best_per_metric.values():
        wins[model] += 1

    leaders = wins[wins >= 2]
    if len(leaders) == 1:
        winner = leaders.index[0]
        won_on = [metric for metric, model in best_per_metric.items() if model == winner]
        explanation = f"{winner} has the lowest {', '.join(won_on)} ({len(won_on)} of 3 metrics)."
    else:
        winner = table[config.TIEBREAK_METRIC].idxmin()
        explanation = (f"No model is best on at least 2 of 3 metrics; {winner} has the "
                       f"lowest {config.TIEBREAK_METRIC}.")
    return winner, explanation, wins


def rolling_origin(cpi, actuals, origins=config.ROLLING_ORIGINS, horizon=config.ROLLING_HORIZON, models=None):
    all_predictions = []
    all_metrics = []
    for origin in origins:
        _, predictions = forecast_from(cpi, origin, horizon=horizon, models=models)
        predictions = attach_actuals(predictions, actuals)

        fold_metrics = metrics_table(predictions)
        fold_metrics.insert(0, "origin", pd.Timestamp(origin))

        all_predictions.append(predictions)
        all_metrics.append(fold_metrics)
    return pd.concat(all_predictions, ignore_index=True), pd.concat(all_metrics, ignore_index=True)


def average_over_folds(fold_metrics):
    averages = fold_metrics.groupby(["model", "variable"], sort=False)[config.METRICS].mean()
    return averages.reset_index()


def select_final_model(main_predictions, rolling_predictions):
    if config.SELECTION_BASIS == "pooled":
        basis = pd.concat([rolling_predictions, main_predictions], ignore_index=True)
    elif config.SELECTION_BASIS == "main_test":
        basis = main_predictions
    else:
        raise ValueError(f"Unknown SELECTION_BASIS: {config.SELECTION_BASIS!r}")

    metrics = metrics_table(basis)
    winner, explanation, wins = select_model(metrics)
    return winner, explanation, wins, metrics


def error_by_step(predictions, variable="cpi"):
    rows = predictions[predictions["variable"] == variable].dropna(subset=["actual"])
    rows = rows.assign(abs_error=rows["error"].abs())
    return rows.pivot_table(index="step", columns="model", values="abs_error", aggfunc="mean")
