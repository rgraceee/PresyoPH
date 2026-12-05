"""Admin authentication for PresyoPH.

Admin accounts live in .streamlit/secrets.toml (ignored by git), with passwords
stored only as salted PBKDF2-SHA256 hashes:

    [admin_users]
    admin = "pbkdf2_sha256$600000$<salt>$<hash>"

Create or change an account from the project folder with:

    python -m app.ui.auth add <username>

A login lasts for the browser session (st.session_state) and ends on logout,
after 30 minutes without activity, or when the page is reloaded.
"""

import getpass
import hashlib
import hmac
import secrets
import sys
import threading
import time
import tomllib
from pathlib import Path

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
SECTION = "admin_users"
SESSION_USER = "admin_user"
SESSION_SEEN = "admin_last_seen"
IDLE_TIMEOUT = 30 * 60          # seconds
MAX_ATTEMPTS = 5                 # failed logins per username ...
LOCKOUT = 5 * 60                 # ... before it is locked for this many seconds

SECRETS_FILE = Path(__file__).resolve().parents[2] / ".streamlit" / "secrets.toml"

_failures = {}                   # username -> (count, first failure time), shared by all sessions
_failures_lock = threading.Lock()


# ── Password hashing ────────────────────────────────────────────────────────

def hash_password(password, salt=None, iterations=ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"{ALGORITHM}${iterations}${salt}${digest.hex()}"


def verify_password(password, stored):
    try:
        algorithm, iterations, salt, expected = stored.split("$")
        if algorithm != ALGORITHM:
            return False
        candidate = hash_password(password, salt, int(iterations)).split("$")[3]
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(candidate, expected)


# ── Accounts and lockout ────────────────────────────────────────────────────

def _users():
    import streamlit as st
    try:
        return dict(st.secrets.get(SECTION, {}))
    except Exception:  # no secrets.toml yet
        return {}


def is_configured():
    return bool(_users())


def lockout_remaining(username):
    with _failures_lock:
        count, first = _failures.get(username, (0, 0.0))
        if count >= MAX_ATTEMPTS:
            remaining = LOCKOUT - (time.time() - first)
            if remaining > 0:
                return int(remaining)
            _failures.pop(username, None)
    return 0


def _record_failure(username):
    with _failures_lock:
        count, first = _failures.get(username, (0, time.time()))
        if time.time() - first > LOCKOUT:
            count, first = 0, time.time()
        _failures[username] = (count + 1, first)


# ── Session ─────────────────────────────────────────────────────────────────

def login(username, password):
    """Check credentials and start an admin session. Returns True on success."""
    import streamlit as st
    username = (username or "").strip()
    if not username or not password or lockout_remaining(username):
        return False
    stored = _users().get(username)
    # Hash even for unknown users so response time does not reveal valid names.
    ok = verify_password(password, stored if stored else hash_password("x"))
    if not (ok and stored):
        _record_failure(username)
        return False
    with _failures_lock:
        _failures.pop(username, None)
    st.session_state[SESSION_USER] = username
    st.session_state[SESSION_SEEN] = time.time()
    return True


def logout():
    import streamlit as st
    for key in (SESSION_USER, SESSION_SEEN):
        st.session_state.pop(key, None)


def current_user():
    """The logged-in admin's username, or None. Ends sessions idle for too long."""
    import streamlit as st
    user = st.session_state.get(SESSION_USER)
    if not user:
        return None
    if time.time() - st.session_state.get(SESSION_SEEN, 0) > IDLE_TIMEOUT or user not in _users():
        logout()
        st.session_state["admin_notice"] = "Your admin session ended. Please log in again."
        return None
    st.session_state[SESSION_SEEN] = time.time()
    return user


def require_admin():
    """Stop the page unless an admin is logged in."""
    import streamlit as st
    user = current_user()
    if not user:
        st.error("This page is for PresyoPH administrators. Please log in first.")
        st.stop()
    return user


# ── Command line: create or update an account ───────────────────────────────

def _write_user(username, password_hash, path=SECRETS_FILE):
    """Add or replace one account in secrets.toml, keeping everything else in the file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    users = dict(tomllib.loads(text).get(SECTION, {})) if text else {}
    users[username] = password_hash

    kept, skipping = [], False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            skipping = stripped == f"[{SECTION}]"
        if not skipping:
            kept.append(line)
    while kept and not kept[-1].strip():
        kept.pop()
    section = [f"[{SECTION}]"] + [f'"{name}" = "{value}"' for name, value in users.items()]
    path.write_text("\n".join(kept + ([""] if kept else []) + section) + "\n", encoding="utf-8")


def main(argv):
    if len(argv) != 3 or argv[1] != "add":
        print("Usage: python -m app.ui.auth add <username>")
        return 1
    username = argv[2].strip()
    if not username.replace("_", "").replace(".", "").isalnum():
        print("Use letters, numbers, dots or underscores for the username.")
        return 1
    password = getpass.getpass(f"New password for {username}: ")
    if len(password) < 8:
        print("Use at least 8 characters.")
        return 1
    if getpass.getpass("Repeat the password: ") != password:
        print("The passwords do not match. Nothing was changed.")
        return 1
    _write_user(username, hash_password(password))
    print(f"Saved admin '{username}' to {SECRETS_FILE} (password stored as a hash). "
          "Restart Streamlit to use it.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
