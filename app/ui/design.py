"""PresyoPH design tokens and the single global CSS string (light theme only).
The stylesheet is loaded from app/ui/static/presyoph.css so there is one
source of truth, injected once via shell.inject_css().
"""

from pathlib import Path

# ── Colour tokens ──────────────────────────────────────────────────────────
INK = "#14261D"
MUTED = "#6B7A72"
ACCENT = "#1F6B4A"
ACCENT_TINT = "#E6F2EA"
AMBER = "#F0A92E"
ORANGE = "#F2762E"
RED = "#E4572E"

CARD_BORDER = "#E8EEE9"
INPUT_BORDER = "#D9E2DC"
CARD_SHADOW = "0 8px 24px rgba(20,38,29,0.05)"
FONT = "Plus Jakarta Sans, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"

INDICATOR_COLORS = {
    "cpi": ACCENT,
    "inflation": AMBER,
    "purchasing_power": ORANGE,
}

MODEL_COLORS = {
    "ARIMA": ACCENT,
    "Linear Regression": AMBER,
    "Moving Average": ORANGE,
    "ETS": "#9CA3AF",
}

ACTUAL_COLOR = "#0F3D36"

_STATIC = Path(__file__).resolve().parent / "static"
CSS = (_STATIC / "presyoph.css").read_text(encoding="utf-8")


def css():
    return CSS
