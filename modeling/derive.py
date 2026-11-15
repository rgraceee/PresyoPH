"""Derive inflation and purchasing power from CPI forecasts."""

import pandas as pd


def to_inflation(cpi, rounded=True):
    inflation = (cpi / cpi.shift(12) - 1) * 100
    inflation = inflation.dropna()
    if rounded:
        inflation = inflation.round(1)
    inflation.name = "inflation"
    return inflation


def to_purchasing_power(cpi, rounded=True):
    purchasing_power = 100 / cpi
    if rounded:
        purchasing_power = purchasing_power.round(2)
    purchasing_power.name = "purchasing_power"
    return purchasing_power


def derive_all(cpi_history, cpi_forecast, rounded=True):
    history_and_forecast = pd.concat([cpi_history, cpi_forecast])
    dates = cpi_forecast.index

    table = pd.DataFrame({"cpi": cpi_forecast})
    table["inflation"] = to_inflation(history_and_forecast, rounded).reindex(dates)
    table["purchasing_power"] = to_purchasing_power(cpi_forecast, rounded)
    return table


def derive_intervals(cpi_history, cpi_lower, cpi_upper, rounded=True):
    history_and_lower = pd.concat([cpi_history, cpi_lower])
    history_and_upper = pd.concat([cpi_history, cpi_upper])
    dates = cpi_lower.index

    table = pd.DataFrame(index=dates)
    table["inflation_lower"] = to_inflation(history_and_lower, rounded).reindex(dates)
    table["inflation_upper"] = to_inflation(history_and_upper, rounded).reindex(dates)
    table["purchasing_power_lower"] = to_purchasing_power(cpi_upper, rounded)
    table["purchasing_power_upper"] = to_purchasing_power(cpi_lower, rounded)
    return table
