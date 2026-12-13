"""Report calculation functions - shared between UI and PDF export."""

from datetime import datetime

import pandas as pd

from app import theme
from app.ui import queries, tokens
from backend import data


REPORT_TYPES = ["Cost-of-Living Summary", "Commodity Price Trends", "Household Purchasing Power",
                "Regional Comparison", "CPI Forecast and Model Results"]


def _at(indicator, month, area):
    series = data.get_series(indicator, end=month, area=area)
    return series.iloc[-1]["value"], series.iloc[-2]["value"] if len(series) > 1 else None


def cost_of_living_summary(month, area):
    findings = []
    for ind in data.INDICATORS:
        now, before = _at(ind, month, area)
        findings.append(f"{theme.INDICATOR_NAMES[ind]}: {theme.format_value(ind, now)} in {month_label(month)}"
                        + (f" ({now - before:+.2f} from the previous month)." if before is not None else "."))
    changes = queries.get_category_changes(1, month, area)
    top = changes.head(3)
    findings.append("Biggest one-month price rises: " + "; ".join(f"{r.label} ({r.change_pct:+.1f}%)" for r in top.itertuples()) + ".")
    cmp_cpi = data.get_category_comparison("cpi", month, area).set_index("label")["value"]
    cmp_inf = data.get_category_comparison("inflation", month, area).set_index("label")["value"]
    table = pd.DataFrame({"CPI (2018=100)": cmp_cpi, "Inflation, year on year (%)": cmp_inf,
                          "Change vs previous month (%)": changes.set_index("label")["change_pct"]}).reset_index(names="Category")
    return findings, table


def commodity_trends(month, area):
    changes = queries.get_category_changes(6, month, area).set_index("label")
    inflation = data.get_category_comparison("inflation", month, area).set_index("label")["value"]
    table = pd.DataFrame({"CPI (2018=100)": changes["value"], "6-month change (%)": changes["change_pct"],
                          "Inflation, year on year (%)": inflation}).reset_index(names="Category")
    fast, slow = changes.iloc[0], changes.iloc[-1]
    findings = [f"Fastest-rising category over six months: {changes.index[0]} ({fast['change_pct']:+.1f}%).",
                f"Slowest-rising category: {changes.index[-1]} ({slow['change_pct']:+.1f}%).",
                f"All items changed {changes.attrs['all_items']:+.1f}% over the same period."]
    return findings, table


def household_purchasing_power(month, area):
    series = data.get_purchasing_power(end=month, area=area).tail(13)
    now, then = series["value"].iloc[-1], series["value"].iloc[0]
    fies = data.get_fies_by_decile(area if area in data.list_areas("region") else data.NATIONAL)
    groups = fies[fies["decile"] != "All Income Groups"]
    findings = [f"Purchasing power of the peso was {now:.2f} in {month_label(month)}, {now - then:+.2f} over the past 12 months.",
                f"FIES 2023: the bottom 10% of earners saved {groups.iloc[0]['savings_rate']:.1f}% of income and the top "
                f"10% {groups.iloc[-1]['savings_rate']:.1f}%. FIES is a 2023 snapshot, not a trend."]
    table = groups.assign(decile=groups["decile"].map(tokens.DECILE_SHORT))[["decile", "income", "expenditure", "savings", "savings_rate"]]
    table.columns = ["Income level", "Income (thousand pesos)", "Expenditure (thousand pesos)", "Savings (thousand pesos)", "Savings rate (%)"]
    return findings, table


def regional_comparison(month, area):
    frames = [data.get_regional_comparison(ind, month).set_index("region")["value"].rename(theme.INDICATOR_SHORT_NAMES[ind])
              for ind in data.INDICATORS]
    table = pd.concat(frames, axis=1).sort_values("CPI", ascending=False).reset_index(names="Region")
    findings = [f"Highest CPI: {table.iloc[0]['Region']} ({table.iloc[0]['CPI']:.1f}); lowest: {table.iloc[-1]['Region']} ({table.iloc[-1]['CPI']:.1f}).",
                f"Highest inflation: {table.sort_values('Inflation').iloc[-1]['Region']} ({table['Inflation'].max():.1f}%)."]
    return findings, table


def forecast_results(month, area):
    info = data.get_model_info()
    frames = [data.get_forecast(v, 12).set_index("date")["forecast"].rename(theme.INDICATOR_SHORT_NAMES[v]) for v in data.INDICATORS]
    table = pd.concat(frames, axis=1).reset_index(names="Month")
    table["Month"] = table["Month"].dt.strftime("%b %Y")
    metrics = data.get_model_metrics("cpi").set_index("model").loc[info["final_model"]]
    findings = [f"Selected model: {info['final_model']} (lowest overall error across six evaluation periods).",
                f"Next-month CPI forecast: {table.iloc[0]['CPI']:.1f}; 12 months ahead: {table.iloc[-1]['CPI']:.1f}.",
                f"CPI forecast error, all evaluation periods: MAE {metrics['mae']:.2f}, RMSE {metrics['rmse']:.2f}, MAPE {metrics['mape']:.2f}%.",
                tokens.FORECAST_DISCLAIMER]
    return findings, table


BUILDERS = {"Cost-of-Living Summary": cost_of_living_summary, "Commodity Price Trends": commodity_trends,
            "Household Purchasing Power": household_purchasing_power, "Regional Comparison": regional_comparison,
            "CPI Forecast and Model Results": forecast_results}


def month_label(value):
    from app.ui.layout import month_label as _month_label
    return _month_label(value)


def area_label(name):
    from app.ui.layout import area_label as _area_label
    return _area_label(name)