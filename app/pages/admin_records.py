"""CPI Records Management: every record submitted through the Admin Dashboard.

Search and filter records, and view, edit or delete one. Only registered for a
logged-in admin (see streamlit_app.py), and it checks the login again here.
"""

from app.ui import auth
from app.ui.admin_ui import flash, header, records_management
from backend import admin_records as ar


def render():
    user = auth.require_admin()
    ar.ensure_table()
    header(user, "CPI Records", "Every CPI record submitted through the Admin Dashboard. "
           "Edits and deletions update the public dashboard right away.")
    flash()
    records_management()


render()
