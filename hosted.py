"""
hosted.py
---------
Everything that only matters when Excelerator runs on a SERVER (Streamlit
Community Cloud, or an always-on machine in your office) instead of as the
desktop exe on one person's laptop.

Hosted mode is switched on by a single setting, EXCELERATOR_MODE = "hosted"
(an environment variable, or a key in .streamlit/secrets.toml / the Community
Cloud "Secrets" box). Without it the app behaves exactly as the desktop app.

What changes when it's on:
  * no gcloud CLI, no key file on disk - Pub/Sub is called directly with a
    service account supplied through secrets (see gcloud_ops.py);
  * the app is behind a password, and REFUSES TO START without one, because
    this tool can publish production baseload messages;
  * every browser session gets its own scratch folder, and results are
    downloaded through the browser instead of opened on the server's screen.

Secrets used (all optional except the first three):
    EXCELERATOR_MODE         = "hosted"
    EXCELERATOR_PASSWORD     = "something long"
    gcp_service_account      = a TOML table with the service-account key fields
      -or-
    GCP_SERVICE_ACCOUNT_JSON = the key file's contents as one JSON string
"""

from __future__ import annotations

import hmac
import json
import os
import shutil
import tempfile
import threading
import time
import zipfile

MIN_PASSWORD_LENGTH = 8

# Brute-force protection, shared by every session on this server: after
# MAX_FAILURES wrong passwords inside WINDOW_SECONDS, all logins are refused
# for LOCKOUT_SECONDS. Deliberately process-wide rather than per-browser,
# since refreshing the page gives an attacker a fresh browser session.
MAX_FAILURES = 8
WINDOW_SECONDS = 600
LOCKOUT_SECONDS = 300

_failures: list = []
_failures_lock = threading.Lock()


# ---------------------------------------------------------------------------
# reading configuration
# ---------------------------------------------------------------------------

def _secret(name: str, default=None):
    """Environment variable first, then Streamlit secrets. Never raises."""
    value = os.environ.get(name)
    if value:
        return value
    try:
        import streamlit as st
        return st.secrets.get(name, default)
    except Exception:
        return default


def is_hosted() -> bool:
    return str(_secret("EXCELERATOR_MODE", "") or "").strip().lower() == "hosted"


def service_account_info():
    """The service-account key as a dict, or None if none is configured /
    it can't be parsed."""
    try:
        import streamlit as st
        table = st.secrets.get("gcp_service_account")
        if table:
            return dict(table)
    except Exception:
        pass

    raw = _secret("GCP_SERVICE_ACCOUNT_JSON")
    if raw:
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None
        except (json.JSONDecodeError, TypeError):
            return None
    return None


def config_problem():
    """
    Returns a human-readable reason hosted mode can't safely start, or None
    if everything needed is in place. The app shows this and STOPS - it fails
    closed rather than running unprotected or without credentials.
    """
    password = _secret("EXCELERATOR_PASSWORD")
    if not password:
        return ("No password is configured. Hosted Excelerator won't start without one, "
                "because anyone who could open the page could trigger production baseloads. "
                "Add EXCELERATOR_PASSWORD to the app's secrets.")
    if len(str(password)) < MIN_PASSWORD_LENGTH:
        return (f"EXCELERATOR_PASSWORD is too short - use at least {MIN_PASSWORD_LENGTH} characters.")

    info = service_account_info()
    if not info:
        if _secret("GCP_SERVICE_ACCOUNT_JSON"):
            return ("GCP_SERVICE_ACCOUNT_JSON is set but isn't valid JSON. Paste the key file's "
                    "entire contents, or use a [gcp_service_account] table instead.")
        return ("No Google service account is configured. Add a [gcp_service_account] table "
                "(or GCP_SERVICE_ACCOUNT_JSON) to the app's secrets.")
    missing = [k for k in ("client_email", "private_key", "token_uri") if not info.get(k)]
    if missing:
        return ("The service account in the secrets is incomplete (missing: " + ", ".join(missing) +
                "). Paste the whole key file, not just part of it.")
    return None


# ---------------------------------------------------------------------------
# password gate
# ---------------------------------------------------------------------------

def locked_for_seconds() -> int:
    """Seconds left on a lockout, or 0 if logins are currently allowed."""
    with _failures_lock:
        now = time.time()
        _failures[:] = [t for t in _failures if now - t < WINDOW_SECONDS]
        if len(_failures) >= MAX_FAILURES:
            remaining = LOCKOUT_SECONDS - (now - _failures[-1])
            return int(remaining) + 1 if remaining > 0 else 0
    return 0


def check_password(candidate: str) -> bool:
    """Constant-time comparison. A wrong guess is recorded toward the lockout;
    nothing is recorded (and nothing is checked) while locked out."""
    if locked_for_seconds() > 0:
        return False
    expected = str(_secret("EXCELERATOR_PASSWORD", "") or "")
    ok = bool(expected) and hmac.compare_digest(
        (candidate or "").encode("utf-8"), expected.encode("utf-8")
    )
    if not ok:
        with _failures_lock:
            _failures.append(time.time())
    return ok


def reset_lockout_for_tests() -> None:
    with _failures_lock:
        _failures.clear()


# ---------------------------------------------------------------------------
# per-session scratch space and downloads
# ---------------------------------------------------------------------------

def base_output_dir() -> str:
    return os.path.join(tempfile.gettempdir(), "excelerator-hosted")


def session_output_root(session_id: str) -> str:
    return os.path.join(base_output_dir(), session_id)


def purge_old_output(max_age_hours: float = 6.0) -> None:
    """Delete session folders (and run zips) untouched for a while, so a
    long-running server doesn't slowly fill its disk. Best-effort."""
    base = base_output_dir()
    if not os.path.isdir(base):
        return
    cutoff = time.time() - max_age_hours * 3600
    for name in os.listdir(base):
        path = os.path.join(base, name)
        try:
            if os.path.getmtime(path) < cutoff:
                shutil.rmtree(path, ignore_errors=True) if os.path.isdir(path) else os.remove(path)
        except OSError:
            pass


def make_zip(folder: str) -> str:
    """Zip every file in a run folder to '<folder>.zip' and return that path."""
    zip_path = folder.rstrip("\\/") + ".zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(os.listdir(folder)):
            full = os.path.join(folder, name)
            if os.path.isfile(full):
                zf.write(full, arcname=name)
    return zip_path
