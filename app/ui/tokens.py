"""Figma colours, notes, and shared wording for the PresyoPH UI."""

INDICATOR_COLORS = {"cpi": "#1F6B4A", "inflation": "#F0A92E", "purchasing_power": "#F2762E"}

MODEL_COLORS = {"ARIMA": "#1F6B4A", "Linear Regression": "#F0A92E", "Moving Average": "#F2762E"}

ACTUAL_COLOR = "#0F3D36"

FIES_COLORS = {"income": "#1F6B4A", "expenditure": "#F0A92E", "savings": "#F2762E"}

LINE_PALETTE = ["#1F6B4A", "#F0A92E", "#F2762E", "#E4572E", "#6FA06B", "#0891B2", "#7C3AED", "#6B7280"]

RANK_COLORS = ["#1F6B4A", "#6FA06B", "#F0A92E", "#F2762E", "#E4572E"]

HIGHLIGHT_COLOR = "#E4572E"

DECILE_SHORT = {
    "All Income Groups": "All families",
    "First Decile": "Bottom 10%",
    "Second Decile": "10–20%",
    "Third Decile": "20–30%",
    "Fourth Decile": "30–40%",
    "Fifth Decile": "40–50%",
    "Sixth Decile": "50–60%",
    "Seventh Decile": "60–70%",
    "Eighth Decile": "70–80%",
    "Ninth Decile": "80–90%",
    "Tenth Decile": "Top 10%",
}

DECILE_LONG = {**DECILE_SHORT, "First Decile": "Bottom 10% (lowest income)", "Tenth Decile": "Top 10% (highest income)"}

INCOME_RANK_AXIS = "Families ranked by income (lowest → highest)"

FIES_NOTE = (
    "**FIES is a 2023 snapshot.** The Family Income and Expenditure Survey is not a monthly series, so these "
    "figures show how families of different income levels compare in 2023. They are not trends and are not "
    "forecast. Families are ranked by income and split into ten equal groups, from the bottom 10% of earners to "
    "the top 10%."
)

PSA_ATTRIBUTION = "Source: Philippine Statistics Authority (PSA), OpenSTAT, via statistics.bettergov.ph."

FORECAST_DISCLAIMER = (
    "Forecasts are statistical estimates based only on historical CPI patterns. They do not account for fuel "
    "prices, weather, disasters, policy changes, or other unexpected events."
)
