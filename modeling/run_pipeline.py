"""Run the full forecasting pipeline and save its outputs."""

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from backend.sources import series
from modeling import config
from modeling import evaluation as ev

OUTPUT_DIR = Path(__file__).resolve().parents[1] / "datasets" / "outputs"

FORECAST_COLUMNS = ["origin", "model", "variable", "date", "step",
                    "forecast", "lower", "upper", "is_selected"]
PREDICTION_COLUMNS = ["evaluation", "origin", "model", "variable", "date", "step",
                      "forecast", "lower", "upper", "actual", "error"]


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


def build_metrics(main, pooled, fold_metrics, final_model):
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
    return metrics


def build_error_by_step(pooled):
    tables = []
    for variable in config.VARIABLES:
        table = ev.error_by_step(pooled, variable).reset_index()
        table = table.melt(id_vars="step", var_name="model", value_name="mae")
        table.insert(0, "variable", variable)
        tables.append(table)
    return pd.concat(tables, ignore_index=True)


def build_model_info(final_model, explanation, wins, final_results):
    final_params = {}
    for name, result in final_results.items():
        final_params[name] = {key: to_json_value(value) for key, value in result.params.items()}

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "final_model": final_model,
        "selection": {
            "variable": config.SELECTION_VARIABLE,
            "basis": config.SELECTION_BASIS,
            "rule": "Lowest error on at least 2 of MAE, RMSE, MAPE; otherwise lowest RMSE.",
            "explanation": explanation,
            "metric_wins": {model: int(count) for model, count in wins.items()},
            "eligible_models": ev.eligible_models(),
        },
        "data": {
            "series": f"{config.TARGET_AREA}, {config.TARGET_ITEM}",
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
        "notes": [
            "Only CPI is modeled. Inflation and purchasing power are derived from the CPI forecast.",
            "The selection basis was changed from the main test to the pooled six origins after the results were seen.",
            "Forecasts rely only on historical CPI and do not account for external factors.",
        ],
    }


def save(files, info):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, frame in files.items():
        frame.to_csv(OUTPUT_DIR / name, index=False, float_format="%.6f", date_format="%Y-%m-%d")
        print(f"  wrote {name:<22} {len(frame):>5} rows")

    (OUTPUT_DIR / "model_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print("  wrote model_info.json")


def run():
    actuals = {name: series(name) for name in config.VARIABLES}
    cpi = actuals["cpi"]

    _, main = ev.forecast_from(cpi, config.TRAIN_END)
    main = ev.attach_actuals(main, actuals)
    rolling, fold_metrics = ev.rolling_origin(cpi, actuals)
    pooled = pd.concat([rolling, main], ignore_index=True)

    final_model, explanation, wins, _ = ev.select_final_model(main, rolling)
    print(f"Final model: {final_model}. {explanation}")

    final_results, final = ev.forecast_from(cpi, config.DATA_END)
    final["is_selected"] = final["model"] == final_model

    files = {
        "forecasts.csv": final[FORECAST_COLUMNS],
        "test_predictions.csv": build_test_predictions(main, rolling),
        "metrics.csv": build_metrics(main, pooled, fold_metrics, final_model),
        "error_by_step.csv": build_error_by_step(pooled),
    }
    info = build_model_info(final_model, explanation, wins, final_results)
    save(files, info)


if __name__ == "__main__":
    run()
