"""Shared interpretation captions for PresyoPH charts.

Every function receives real plotted numbers and returns 1-3 plain English
sentences that a non-technical Filipino household reader can understand.
Captions change whenever the Region, Month, Period, selected categories, or
any other control changes — nothing is hardcoded.

Number formatting rules (used everywhere):
- CPI: index points, one decimal  (e.g. 132.4)
- Percent changes, inflation, savings rates: one decimal + percent sign  (e.g. +4.2%)
- Peso purchasing power: two decimals + peso sign  (e.g. ₱0.82)
- Budgets, shortfalls, spending: thousand separators, no decimals  (e.g. ₱15,000)
"""

from datetime import datetime


def _cpi(v):
    """Format a CPI value as index points with one decimal."""
    try:
        return f"{float(v):.1f}"
    except (TypeError, ValueError):
        return "n/a"


def _pct(v):
    """Format a percentage with one decimal and a sign."""
    try:
        return f"{float(v):+.1f}%"
    except (TypeError, ValueError):
        return "n/a"


def _pp(v):
    """Format purchasing power with two decimals and the peso sign."""
    try:
        return f"₱{float(v):.2f}"
    except (TypeError, ValueError):
        return "n/a"


def _money(v):
    """Format a money amount with thousand separators, no decimals."""
    try:
        return f"₱{float(v):,.0f}"
    except (TypeError, ValueError):
        return "n/a"


def _area_word(area):
    """Return 'in <Area>' when the area is not the national figure, else ''."""
    if not area:
        return ""
    if str(area).strip().lower() in ("philippines", "national"):
        return ""
    return f"in {area}"


def _period_phrase(period_label):
    """Return a human-friendly period phrase from the selected period label."""
    return period_label


# ── Dashboard: Price Trend (Selected Categories) ────────────────────────────

def price_trend_caption(chips, series_by_chip, period_label, area):
    """Caption for the Price Trend chart (one line per selected category)."""
    if not chips:
        return "Select at least one category to see the price trend."
    if not series_by_chip:
        area_word = _area_word(area)
        area_part = f" {area_word}" if area_word else ""
        return f"No CPI data for the selected categories{area_part} during {period_label}."

    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    valid = [(chip, series_by_chip[chip])
             for chip in chips
             if chip in series_by_chip and len(series_by_chip[chip]) > 0]

    if not valid:
        return "Not enough data to describe the price trend."

    # Sentence 1: highest and lowest at the last plotted month
    ends = [(chip, float(s.iloc[-1])) for chip, s in valid]
    hi_chip, hi_val = max(ends, key=lambda x: x[1])
    lo_chip, lo_val = min(ends, key=lambda x: x[1])
    s1 = (f"{hi_chip} is the highest at {_cpi(hi_val)}, "
          f"while {lo_chip} is the lowest at {_cpi(lo_val)}{area_part}.")

    # Sentence 2: direction for up to two categories
    parts = []
    for chip, s in valid[:2]:
        first = float(s.iloc[0])
        last = float(s.iloc[-1])
        change = last - first
        if change > 0:
            direction = "rose"
        elif change < 0:
            direction = "fell"
        else:
            direction = "was flat"
        parts.append(f"{chip} {direction} from {_cpi(first)} to {_cpi(last)} ({change:+.1f} index points).")
    s2 = " ".join(parts)

    # Sentence 3: overall direction across all selected categories
    changes = [float(s.iloc[-1]) - float(s.iloc[0]) for _, s in valid]
    if all(c > 0 for c in changes):
        s3 = f"All selected categories rose over {period_label}."
    elif all(c < 0 for c in changes):
        s3 = f"All selected categories fell over {period_label}."
    else:
        # Name any that moved opposite to the majority
        majority_up = sum(1 for c in changes if c > 0) >= sum(1 for c in changes if c < 0)
        if majority_up:
            fell = [chip for chip, s in valid
                    if float(s.iloc[-1]) - float(s.iloc[0]) < 0]
            if fell:
                s3 = (f"Most selected categories rose over {period_label}, "
                      f"except {', '.join(fell)} which fell.")
            else:
                s3 = f"Most selected categories rose over {period_label}."
        else:
            rose = [chip for chip, s in valid
                    if float(s.iloc[-1]) - float(s.iloc[0]) > 0]
            if rose:
                s3 = (f"Most selected categories fell over {period_label}, "
                      f"except {', '.join(rose)} which rose.")
            else:
                s3 = f"The selected categories moved in different directions over {period_label}."

    return " ".join([s1, s2, s3]).strip()


# ── Dashboard & Forecasting: Forecast chart ───────────────────────────────

def forecast_caption(variable, history, forecast, horizon, final_model):
    """Caption for a Historical vs. Forecast chart."""
    name = {"cpi": "Consumer Price Index",
            "inflation": "Inflation rate",
            "purchasing_power": "Peso purchasing power"}.get(variable, variable)

    if history.empty or forecast.empty:
        return f"Not enough data to show a {name.lower()} forecast."

    last_actual = float(history["value"].iloc[-1])
    first_forecast = float(forecast["forecast"].iloc[0])
    last_forecast = float(forecast["forecast"].iloc[-1])
    lower = float(forecast["lower"].iloc[-1])
    upper = float(forecast["upper"].iloc[-1])
    diff = last_forecast - last_actual

    if variable == "purchasing_power":
        unit_word = "pesos"
        dir_word = "rise to" if diff >= 0 else "fall to"
        s1 = (f"{name} is {dir_word} {_pp(last_forecast)} in {horizon} months, "
              f"from {_pp(last_actual)} now, with a 95% range of "
              f"{_pp(lower)} to {_pp(upper)}.")
    else:
        dir_word = "rise to" if diff >= 0 else "fall to"
        s1 = (f"{name} is estimated to {dir_word} {_cpi(last_forecast)} in {horizon} months, "
              f"from {_cpi(last_actual)} now, with a 95% range of "
              f"{_cpi(lower)} to {_cpi(upper)}.")

    s2 = ("This is an estimate based on past patterns using the " + final_model +
          " model, not a certain outcome. Actual values may fall inside or outside the range.")
    return f"{s1} {s2}"


def forecast_origin_note(origin_date):
    """Neutral note showing the forecast origin date."""
    if origin_date is None:
        return None
    return f"Forecast based on data through {origin_date:%b %Y}."


def forecast_staleness_note(origin_date, latest_db_date):
    """Stronger warning when the CSV origin is older than the latest DB month."""
    if origin_date is None or latest_db_date is None:
        return None
    if origin_date < latest_db_date:
        return (f"Forecasts are based on data through {origin_date:%b %Y}, but your database "
                f"has newer data through {latest_db_date:%b %Y}. Re-run the forecasting pipeline to refresh.")
    return None


# ── Regional Comparison: Regional Ranking ─────────────────────────────────

def regional_caption(ranking, indicator, selected, date_label):
    """Caption for the Regional Ranking chart."""
    if ranking.empty:
        return "No regional data available for the selected indicator and month."

    names = {"cpi": "Consumer Price Index",
             "inflation": "Inflation rate",
             "purchasing_power": "Peso purchasing power"}
    name = names.get(indicator, indicator)

    top = ranking.iloc[0]
    bottom = ranking.iloc[-1]
    top_name = top["region"]
    bottom_name = bottom["region"]
    top_val = float(top["value"])
    bottom_val = float(bottom["value"])
    gap = abs(top_val - bottom_val)

    if indicator == "cpi":
        s1 = (f"{name} is highest in {top_name} at {_cpi(top_val)} and lowest in "
              f"{bottom_name} at {_cpi(bottom_val)}, a gap of {_cpi(gap)} index points.")
    elif indicator == "inflation":
        s1 = (f"Prices are rising fastest in {top_name} at {_pct(top_val)} and slowest in "
              f"{bottom_name} at {_pct(bottom_val)}, a gap of {abs(top_val - bottom_val):.1f} percentage points.")
    else:  # purchasing_power
        s1 = (f"The peso buys the least in {top_name} at {_pp(top_val)} and the most in "
              f"{bottom_name} at {_pp(bottom_val)}, a gap of {_pp(gap)}.")

    selected_val = ranking.loc[ranking["region"] == selected, "value"]
    if not selected_val.empty:
        sv = float(selected_val.iloc[0])
        s2 = f"The selected region, {selected}, is at {_cpi(sv) if indicator == 'cpi' else _pct(sv) if indicator == 'inflation' else _pp(sv)}."
    else:
        s2 = ""

    return f"{s1} {s2}".strip()


# ── Household Necessities: Category Comparison ────────────────────────────

def category_comparison_caption(ranking, date_label, area):
    """Caption for the Category Comparison chart."""
    if ranking.empty:
        return "No category data available for the selected month and area."

    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    top = ranking.iloc[0]
    bottom = ranking.iloc[-1]
    top_name = top["label"]
    bottom_name = bottom["label"]
    top_val = float(top["value"])
    bottom_val = float(bottom["value"])
    gap = abs(top_val - bottom_val)

    s1 = (f"{top_name} has the highest CPI at {_cpi(top_val)}, while {bottom_name} is "
          f"lowest at {_cpi(bottom_val)}, a gap of {_cpi(gap)} index points{area_part} as of {date_label}.")
    return s1


# ── Household Necessities: Fastest-Rising Categories list ─────────────────

def fastest_rising_caption(changes, period_label, area):
    """Caption for the Fastest-Rising Categories ranked list."""
    if changes.empty:
        return "No category change data available for the selected period and area."

    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    top = changes.iloc[0]
    bottom = changes.iloc[-1]
    top_name = top["label"]
    bottom_name = bottom["label"]
    top_change = float(top["change_pct"])
    bottom_change = float(bottom["change_pct"])

    s1 = (f"{top_name} rose the fastest at {top_change:+.1f}% over {period_label}, "
          f"while {bottom_name} changed the least at {bottom_change:+.1f}%{area_part}.")
    return s1


# ── Price Trends: CPI and Inflation Trend ─────────────────────────────────

def cpi_inflation_caption(cpi_series, inflation_series, start_label, end_label, area, period_label):
    """Caption for the dual-axis CPI and Inflation chart."""
    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    if cpi_series.empty:
        return f"No CPI data{area_part} during {period_label}."

    c_first = float(cpi_series["value"].iloc[0])
    c_last = float(cpi_series["value"].iloc[-1])
    c_change = c_last - c_first
    c_dir = "rose" if c_change > 0 else "fell" if c_change < 0 else "was flat"

    s1 = (f"CPI {c_dir} from {_cpi(c_first)} in {start_label} to {_cpi(c_last)} in {end_label} "
          f"({c_change:+.1f} index points){area_part} during {period_label}.")

    if inflation_series.empty:
        return s1 + " Inflation data is not available for this period."

    i_vals = inflation_series["value"]
    i_high = float(i_vals.max())
    i_low = float(i_vals.min())
    i_avg = float(i_vals.mean())
    i_high_date = inflation_series.loc[i_vals.idxmax(), "date"]
    i_low_date = inflation_series.loc[i_vals.idxmin(), "date"]

    s2 = (f"Inflation ranged from {i_low:.1f}% ({i_low_date:%b %Y}) to "
          f"{i_high:.1f}% ({i_high_date:%b %Y}), averaging {i_avg:.1f}%.")
    return f"{s1} {s2}"


# ── Purchasing Power: Purchasing Power Trend ──────────────────────────────

def purchasing_power_caption(series, area, view, period_label, start_date, end_date):
    """Caption for the Purchasing Power Trend chart."""
    if series.empty:
        area_word = _area_word(area)
        return f"No purchasing power data{area_word} available."

    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    first = float(series["value"].iloc[0])
    last = float(series["value"].iloc[-1])
    change = last - first
    pct_change = (last / first - 1) * 100 if first else 0

    if len(series) == 1:
        return f"Only one data point ({_pp(first)}, {start_date:%b %Y}){area_part}; no change to report."

    dir_word = "rose" if change > 0 else "fell" if change < 0 else "was flat"
    s1 = (f"Purchasing power {dir_word} from {_pp(first)} in {start_date:%b %Y} "
          f"to {_pp(last)} in {end_date:%b %Y} ({_pct(pct_change)}){area_part}.")

    if len(series) <= 2:
        s2 = "Period is too short to show a trend."
    elif change < 0:
        s2 = "This means the peso buys less than it did at the start of the period."
    elif change > 0:
        s2 = "This means the peso buys more than it did at the start of the period."
    else:
        s2 = "The purchasing power of the peso is essentially unchanged."
    return f"{s1} {s2}"


# ── Purchasing Power: Income, Spending and Savings by Income Group ────────

def fies_caption(groups, group, area):
    """Caption for the Income, Spending and Savings by Income Group chart."""
    if groups.empty:
        return "No FIES household data available for the selected area."

    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    groups = groups.copy()
    groups["rate"] = groups["savings"] / groups["income"] * 100

    top = groups.iloc[-1]   # highest income group (sorted ascending by decile)
    bottom = groups.iloc[0] # lowest income group

    top_rate = float(top["rate"])
    bottom_rate = float(bottom["rate"])

    def _saving_words(rate, name):
        if rate > 0:
            return f"{name} save {rate:.1f}% of income"
        elif rate < 0:
            return f"{name} spend {abs(rate):.1f}% more than they earn (a deficit)"
        else:
            return f"{name} break even"

    s1 = (f"{_saving_words(top_rate, 'The top 10% of earners')}{area_part}, "
          f"while {_saving_words(bottom_rate, 'the bottom 10%')}. "
          f"The selected group ({group}) is shown in the chart.")

    # Check for deficits
    deficit_groups = groups[groups["rate"] < 0]
    if not deficit_groups.empty:
        names = ", ".join(deficit_groups["decile"].tolist())
        s2 = f"The following groups run a deficit: {names}."
    else:
        s2 = "All groups shown save a portion of their income."
    return f"{s1} {s2}"


# ── Budget Check: Funded vs unfunded by month ─────────────────────────────

def budget_caption(result, period, area, hsize):
    """Caption for the Funded vs unfunded by month chart."""
    if "error" in result:
        return result["error"]

    monthly_costs = result["monthly_costs"]
    budget_total = result["budget_total"]
    gap = result["gap"]
    runway = result["runway"]
    used_national = result.get("used_national_fies", False)

    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    fully_covered = 0
    shortfall_months = []
    remaining = budget_total
    for i, cost in enumerate(monthly_costs):
        if remaining >= cost:
            fully_covered += 1
            remaining -= cost
        else:
            shortfall_months.append((i + 1, cost - remaining))
            remaining = 0

    s1 = (f"For a {hsize}-person household{area_part}, your budget of {_money(budget_total)} "
          f"fully covers {fully_covered} of {period} month(s).")

    if shortfall_months:
        m, short = shortfall_months[0]
        s2 = (f"Month {m} has a shortfall of {_money(short)}. "
              f"Your budget runs out in month {m}.")
    elif gap >= 0:
        s2 = f"Your budget covers every month with {_money(gap)} to spare."
    else:
        s2 = f"Your budget falls short by {_money(abs(gap))} over {period} month(s)."

    if result.get("cpi_region") != area:
        s3 = (f"Regional FIES data was not available for {area}, so the national FIES figure was used; "
              f"CPI adjustment uses {result['cpi_region']} data. Later months use forecast CPI and are estimates.")
    else:
        s3 = "Later months use forecast CPI and are estimates."
    return f"{s1} {s2} {s3}".strip()


# ── Dashboard: Savings by Household Income Group ──────────────────────────

def savings_caption(groups, area):
    """Caption for the Savings by Household Income Group chart."""
    if groups.empty:
        area_word = _area_word(area)
        return f"No savings data{area_word} available."

    area_word = _area_word(area)
    area_part = f" {area_word}" if area_word else ""
    groups = groups.copy()
    groups["rate"] = groups["savings"] / groups["income"] * 100

    top = groups.iloc[-1]
    bottom = groups.iloc[0]
    top_rate = float(top["rate"])
    bottom_rate = float(bottom["rate"])

    def _saving_words(rate, name):
        if rate > 0:
            return f"{name} save {rate:.1f}% of income"
        elif rate < 0:
            return f"{name} spend {abs(rate):.1f}% more than they earn (a deficit)"
        else:
            return f"{name} break even"

    s1 = (f"{_saving_words(top_rate, 'The top 10% of earners')}{area_part}, "
          f"while {_saving_words(bottom_rate, 'the bottom 10%')}. FIES 2023 snapshot; not affected by filters.")

    deficit_groups = groups[groups["rate"] < 0]
    if not deficit_groups.empty:
        names = ", ".join(deficit_groups["decile"].tolist())
        s2 = f"The following groups run a deficit: {names}."
    else:
        s2 = "All groups shown save a portion of their income."
    return f"{s1} {s2}"
