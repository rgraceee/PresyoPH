"""Admin Login page. The public dashboard never needs a login; this is for administrators only."""

import streamlit as st

from app.ui import auth, shell
from app.ui.components import md, section_card


def render():
    shell.page_header("Admin Login", "For PresyoPH administrators. The public dashboard does not need a login.")

    notice = st.session_state.pop("admin_notice", None)
    if notice:
        st.info(notice, icon=":material/info:")

    _, middle, _ = st.columns([1, 1.6, 1])
    with middle:
        if auth.current_user():
            with section_card("You are logged in", f"Signed in as {auth.current_user()}.", icon="users"):
                if st.button("Go to the Admin Dashboard", type="primary", use_container_width=True):
                    st.session_state["_goto"] = "admin"
                    st.rerun()
            return

        if not auth.is_configured():
            with section_card("No admin account yet", "Create one on the computer that runs PresyoPH.", icon="users"):
                md('<div class="pp-chart-note">In the project folder, run:</div>')
                st.code("python -m app.ui.auth add admin", language="bash")
                md('<div class="pp-chart-note">Then restart Streamlit. The password is stored only as a hash in '
                   '<code>.streamlit/secrets.toml</code>, which is not uploaded to GitHub.</div>')
            return

        with section_card("Sign in", "Enter your administrator username and password.", icon="users"):
            with st.form("admin_login_form", clear_on_submit=False):
                username = st.text_input("Username", key="admin_login_username", autocomplete="username")
                password = st.text_input("Password", type="password", key="admin_login_password",
                                         autocomplete="current-password")
                submitted = st.form_submit_button("Log in", type="primary", use_container_width=True)

            if submitted:
                locked = auth.lockout_remaining(username.strip())
                if locked:
                    st.error(f"Too many failed attempts. Try again in {max(1, locked // 60)} minute(s).")
                elif auth.login(username, password):
                    st.session_state["_goto"] = "admin"
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")


render()
