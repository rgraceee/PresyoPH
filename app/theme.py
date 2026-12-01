"""Colours and number formats shared by the dashboard pages."""

INDICATOR_COLORS = {
    "cpi": "#1F6B4A",
    "inflation": "#F0A92E",
    "purchasing_power": "#F2762E",
}

MODEL_COLORS = {
    "ARIMA": "#1F6B4A",
    "Linear Regression": "#F0A92E",
    "Moving Average": "#F2762E",
    "ETS": "#9CA3AF",
}

ACTUAL_COLOR = "#0F3D36"
MUTED_COLOR = "#6B7A72"

# Distinct, colorblind-friendly colour per commodity group. Transport (teal) and
# Health (amber) are clearly different. Order matches list_categories() sorting.
CATEGORY_COLORS = {
    "Food and non-alcoholic beverages": "#1F6B4A",
    "Alcoholic beverages and tobacco": "#B91C1C",
    "Clothing and footwear": "#CA8A04",
    "Housing, water, electricity, gas and other fuels": "#0EA5E9",
    "Furnishings, household equipment and maintenance": "#8B5CF6",
    "Health": "#F59E0B",
    "Transport": "#14B8A6",
    "Information and communication": "#DB2777",
    "Recreation, sport and culture": "#6366F1",
    "Education services": "#4338CA",
    "Restaurants and accommodation services": "#F43F5E",
    "Financial services": "#0891B2",
    "Personal care and miscellaneous goods and services": "#A855F7",
}

CATEGORY_SHORT = {
    "Food and non-alcoholic beverages": "Food",
    "Alcoholic beverages and tobacco": "Alcohol and tobacco",
    "Clothing and footwear": "Clothing",
    "Housing, water, electricity, gas and other fuels": "Housing and utilities",
    "Furnishings, household equipment and maintenance": "Furnishings",
    "Health": "Health",
    "Transport": "Transport",
    "Information and communication": "Communication",
    "Recreation, sport and culture": "Recreation",
    "Education services": "Education",
    "Restaurants and accommodation services": "Restaurants and hotels",
    "Financial services": "Financial",
    "Personal care and miscellaneous goods and services": "Personal care",
}

INDICATOR_NAMES = {
    "cpi": "Consumer Price Index",
    "inflation": "Inflation rate",
    "purchasing_power": "Purchasing power of the peso",
}

INDICATOR_SHORT_NAMES = {
    "cpi": "CPI",
    "inflation": "Inflation",
    "purchasing_power": "Purchasing power",
}

INDICATOR_UNITS = {
    "cpi": "Index (2018 = 100)",
    "inflation": "Percent, year on year",
    "purchasing_power": "Pesos (2018 = ₱1.00)",
}


def format_value(indicator, value):
    if value is None:
        return "–"
    if indicator == "cpi":
        return f"{value:,.1f}"
    if indicator == "inflation":
        return f"{value:.1f}%"
    return f"₱{value:.2f}"


def format_error(indicator, value):
    if indicator == "cpi":
        return f"{value:.2f} pts"
    if indicator == "inflation":
        return f"{value:.2f} pp"
    return f"₱{value:.3f}"


PLOTLY_HOVER_FORMATS = {
    "cpi": ".2f",
    "inflation": ".1f",
    "purchasing_power": ".2f",
}
