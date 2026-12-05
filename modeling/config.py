"""Model evaluation settings for the CPI forecasting models."""

import pandas as pd

from backend import data as backend_data

TARGET_AREA = "PHILIPPINES"
TARGET_ITEM = "0 - ALL ITEMS"
VARIABLES = ["cpi", "inflation", "purchasing_power"]

DATA_START = pd.Timestamp("2018-01-01")
DATA_END = pd.Timestamp("2026-11-01")

TEST_MONTHS = 12
TRAIN_END = pd.Timestamp("2025-08-01")
TEST_START = pd.Timestamp("2025-09-01")
# The test window stays fixed at Sep 2025 - Aug 2026 (the period reported in the
# modeling doc). Data after Aug 2026 is used only for the final forecast.
TEST_END = pd.Timestamp("2026-08-01")

TEST_SUBPERIODS = {
    "full test (Sep 2025 - Aug 2026)": (TEST_START, TEST_END),
    "before shock (Sep 2025 - Feb 2026)": (pd.Timestamp("2025-09-01"), pd.Timestamp("2026-02-01")),
    "after shock (Mar 2026 - Aug 2026)": (pd.Timestamp("2026-03-01"), pd.Timestamp("2026-08-01")),
}

HORIZON = 12
DASHBOARD_HORIZONS = [3, 6, 12]

ROLLING_ORIGINS = pd.date_range("2022-08-01", "2024-08-01", freq="6MS")
ROLLING_HORIZON = HORIZON

ALL_AREAS = [TARGET_AREA] + backend_data.list_areas("region")

PROPOSAL_MODELS = ["ARIMA", "Linear Regression", "Moving Average", "Naive", "Seasonal Naive"]

ARIMA_D = 1
ARIMA_P_VALUES = [0, 1, 2]
ARIMA_Q_VALUES = [0, 1, 2]
ARIMA_SEASONAL_CANDIDATES = [(0, 0, 0, 0), (1, 0, 0, 12)]
AIC_TOLERANCE = 2.0

MA_WINDOWS = [3, 6, 12]
VALIDATION_MONTHS = 12

INTERVAL_LEVEL = 0.95

SELECTION_VARIABLE = "cpi"
SELECTION_BASIS = "pooled"
METRICS = ["MAE", "RMSE", "MAPE"]
TIEBREAK_METRIC = "RMSE"

# Inflation early-warning thresholds (Bangko Sentral ng Pilipinas target range).
# Source: BSP inflation target of 2–4 percent.
INFLATION_TARGET_LOW = 2.0
INFLATION_TARGET_HIGH = 4.0
