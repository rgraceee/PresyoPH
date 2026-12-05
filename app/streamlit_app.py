"""PresyoPH dashboard entry point."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st

from app.ui import auth, shell

st.set_page_config(page_title="PresyoPH", page_icon=":material/monitoring:", layout="wide")

DEFAULT_PAGE = "home"

SCREENS = [
    ("home", "pages/dashboard.py", "Dashboard", ":material/home:", "dashboard"),
    ("trends", "pages/trends.py", "Price Trends", ":material/trending_up:", "price-trends"),
    ("categories", "pages/categories.py", "Household Necessities", ":material/shopping_basket:", "household-necessities"),
    ("finances", "pages/finances.py", "Purchasing Power", ":material/account_balance_wallet:", "purchasing-power"),
    ("regional", "pages/regional.py", "Household Analysis", ":material/groups:", "household-analysis"),
    ("budget_check", "pages/budget_check.py", "Budget Check", ":material/attach_money:", "budget-check"),
    ("forecasting", "pages/forecasts.py", "Forecasting", ":material/calendar_month:", "forecasting"),
    ("reports", "pages/reports.py", "Reports", ":material/description:", "reports"),
    ("explorer", "pages/data_explorer.py", "Data Explorer", ":material/table_chart:", "data-explorer"),
    ("about", "pages/about.py", "About / Methodology", ":material/info:", "about"),
]
# The login page is public. The Admin Dashboard is only registered for a
# logged-in admin, so its URL does not exist for anyone else.
ADMIN_SCREENS = [("login", "pages/admin_login.py", "Admin Login", ":material/login:", "login")]
if auth.current_user():
    ADMIN_SCREENS += [
        ("admin", "pages/admin_dashboard.py", "Admin Dashboard", ":material/admin_panel_settings:", "admin"),
        ("admin_records", "pages/admin_records.py", "CPI Records", ":material/table_view:", "admin-records"),
    ]

PAGES = {key: st.Page(path, title=title, icon=icon, url_path=url, default=(key == DEFAULT_PAGE))
         for key, path, title, icon, url in SCREENS + ADMIN_SCREENS}

shell.inject_css()
shell.sidebar(PAGES)
shell.topbar(PAGES)
st.navigation(list(PAGES.values()), position="hidden").run()
shell.footer()
