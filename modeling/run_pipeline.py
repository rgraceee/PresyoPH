"""Run the full forecasting pipeline and save its outputs for every area."""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from backend.sources import series
from modeling import config
from modeling import evaluation as ev

OUTPUT_DIR = Path(__file__).resolve().parents[1] / "datasets" / "outputs"

FORECAST_COLUMNS = ["origin", "model", "variable", "date", "step",
                    "forecast", "lower", "upper", "is_selected", "area"]
PREDICTION_COLUMNS = ["evaluation", "origin", "model", "variable", "date", "step",
                      "forecast", "lower", "upper", "actual", "error", "area"]


def to_json_value(value):
    if isinstance(value, tuple):
        return list(value)
    if hasattr(value, "item"):
        return value.item()
    return value


def label_metrics(metrics, evaluation, period):
    labelled = metrics.rename(columns={"MAE": "mae", "RMSE": "rmse", "MAPE": "mape"})
    labelled.insert(0, "period", period)
    labelled.insert(0, "evaluation", evaluation)
    return labelled


def build_test_predictions(main, rolling):
    predictions = pd.concat([
        main.assign(evaluation="main_test"),
        rolling.assign(evaluation="rolling_origin"),
    ], ignore_index=True)
    return predictions[PREDICTION_COLUMNS]


def build_metrics(main, pooled, fold_metrics, final_model, area):
    frames = [label_metrics(ev.metrics_table(pooled), "pooled", "all six origins")]

    for label, (start, end) in config.TEST_SUBPERIODS.items():
        frames.append(label_metrics(ev.metrics_table(main, start, end), "main_test", label))

    for origin, group in fold_metrics.groupby("origin"):
        frames.append(label_metrics(group.drop(columns="origin"), "rolling_fold", f"origin {origin:%Y-%m}"))

    frames.append(label_metrics(ev.average_over_folds(fold_metrics), "rolling_average", "mean of five folds"))

    metrics = pd.concat(frames, ignore_index=True)
    metrics["is_selected_model"] = metrics["model"] == final_model

    if config.SELECTION_BASIS == "pooled":
        metrics["used_for_selection"] = metrics["evaluation"] == "pooled"
    else:
        full_test = list(config.TEST_SUBPERIODS)[0]
        metrics["used_for_selection"] = (metrics["evaluation"] == "main_test") & (metrics["period"] == full_test)

    metrics.insert(0, "area", area)
    return metrics


def build_error_by_step(pooled, area):
    tables = []
    for variable in config.VARIABLES:
        table = ev.error_by_step(pooled, variable).reset_index()
        table = table.melt(id_vars="step", var_name="model", value_name="mae")
        table.insert(0, "variable", variable)
        table.insert(0, "area", area)
        tables.append(table)
    return pd.concat(tables, ignore_index=True)


def build_area_info(area, final_model, explanation, wins, final_results,
                    significance, residual_check):
    final_params = {}
    for name, result in final_results.items():
        final_params[name] = {key: to_json_value(value) for key, value in result.params.items()}

    return {
        "area": area,
        "final_model": final_model,
        "explanation": explanation,
        "selection": {
            "variable": config.SELECTION_VARIABLE,
            "basis": config.SELECTION_BASIS,
            "rule": "Lowest error on at least 2 of MAE, RMSE, MAPE; otherwise lowest RMSE.",
        },
        "metric_wins": {model: int(count) for model, count in wins.items()},
        "significance": significance,
        "residual_autocorrelation": residual_check,
        "data": {
            "series": f"{area}, {config.TARGET_ITEM}",
            "start": f"{config.DATA_START:%Y-%m}",
            "end": f"{config.DATA_END:%Y-%m}",
            "train_end": f"{config.TRAIN_END:%Y-%m}",
            "test": f"{config.TEST_START:%Y-%m} to {config.TEST_END:%Y-%m}",
            "rolling_origins": [f"{origin:%Y-%m}" for origin in config.ROLLING_ORIGINS],
        },
        "forecast": {
            "origin": f"{config.DATA_END:%Y-%m}",
            "horizon_months": config.HORIZON,
            "dashboard_horizons": config.DASHBOARD_HORIZONS,
            "interval_level": config.INTERVAL_LEVEL,
        },
        "final_model_params": final_params,
    }


def save(files, info):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in files.items():
        frame.to_csv(OUTPUT_DIR / name, index=False, float_format="%.6f", date_format="%Y-%m-%d")
        print(f"  wrote {name:<22} {len(frame):>5} rows")

    (OUTPUT_DIR / "model_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print("  wrote model_info.json")


def run():
    all_forecasts = []
    all_test_predictions = []
    all_metrics = []
    all_error_by_step = []
    area_infos = {}
    model_wins = {model: 0 for model in config.PROPOSAL_MODELS}

    for area in config.ALL_AREAS:
        print(f"\n=== Area: {area} ===")
        actuals = {name: series(name, area=area) for name in config.VARIABLES}
        cpi = actuals["cpi"]

        _, main = ev.forecast_from(cpi, config.TRAIN_END)
        main = ev.attach_actuals(main, actuals)
        rolling, fold_metrics = ev.rolling_origin(cpi, actuals)
        pooled = pd.concat([rolling, main], ignore_index=True)

        final_model, explanation, wins, _ = ev.select_final_model(main, rolling)
        model_wins[final_model] = model_wins.get(final_model, 0) + 1
        print(f"Final model: {final_model}. {explanation}")

        # Significance test: selected model vs each baseline on pooled rolling-origin errors.
        cpi_rolling = rolling[(rolling["variable"] == "cpi")]
        error_pivot = cpi_rolling.pivot_table(index=["origin", "step"], columns="model", values="error")
        significance = {}
        if final_model in error_pivot.columns:
            selected_errors = error_pivot[final_model].values
            for baseline in ("Naive", "Seasonal Naive"):
                if baseline in error_pivot.columns:
                    stat, p = ev.diebold_mariano(selected_errors, error_pivot[baseline].values)
                    significance[baseline] = {"statistic": stat, "p_value": p}

        # ARIMA residual autocorrelation check.
        residual_check = {}
        final_results, final = ev.forecast_from(cpi, config.DATA_END)
        if "ARIMA" in final_results:
            residual_check = ev.arima_residual_autocorrelation(final_results["ARIMA"].fitted)

        final["is_selected"] = final["model"] == final_model
        final["area"] = area

        main["area"] = area
        rolling["area"] = area

        all_forecasts.append(final[FORECAST_COLUMNS])
        all_test_predictions.append(build_test_predictions(main, rolling))
        all_metrics.append(build_metrics(main, pooled, fold_metrics, final_model, area))
        all_error_by_step.append(build_error_by_step(pooled, area))

        area_infos[area] = build_area_info(
            area, final_model, explanation, wins, final_results, significance, residual_check)

    forecasts = pd.concat(all_forecasts, ignore_index=True)
    test_predictions = pd.concat(all_test_predictions, ignore_index=True)
    metrics = pd.concat(all_metrics, ignore_index=True)
    error_by_step = pd.concat(all_error_by_step, ignore_index=True)

    files = {
        "forecasts.csv": forecasts,
        "test_predictions.csv": test_predictions,
        "metrics.csv": metrics,
        "error_by_step.csv": error_by_step,
    }
    info = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "selection": {
            "variable": config.SELECTION_VARIABLE,
            "basis": config.SELECTION_BASIS,
            "rule": "Lowest error on at least 2 of MAE, RMSE, MAPE; otherwise lowest RMSE.",
            "eligible_models": config.PROPOSAL_MODELS,
        },
        "areas": area_infos,
        "model_wins_summary": {model: int(count) for model, count in model_wins.items()},
        "notes": [
            "Only CPI is modeled. Inflation and purchasing power are derived from the CPI forecast.",
            "Forecasts rely only on historical CPI and do not account for external factors.",
            "Naive and Seasonal Naive baselines added for comparison.",
            "Linear Regression interval does not widen with horizon (known limitation).",
            "Moving Average interval may sit entirely above its forecast at longer steps (known limitation).",
        ],
    }
    save(files, info)


if __name__ == "__main__":
    run()
