"""Google sign-in with the OAuth client shipped in the official google-colab-cli.

The refresh token stays in the operating system keyring, under this app's own
name. It is never printed, logged or written to a file.
"""

from __future__ import annotations

import json
import threading
from importlib import resources

import keyring
from google.auth.exceptions import RefreshError
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from keyring.errors import KeyringError

from .config import CONFIG, tr

SERVICE, USER = "gpu-taxi-cloud", "google"
SCOPES = ["openid", "https://www.googleapis.com/auth/userinfo.email",
          "https://www.googleapis.com/auth/cloud-platform", "https://www.googleapis.com/auth/colaboratory"]
# Google shows a code to copy here, for when the browser cannot reach this computer.
CODE_PAGE = "https://sdk.cloud.google.com/applicationdefaultauthcode.html"


class NotLoggedIn(RuntimeError):
    pass


_lock = threading.RLock()
_creds: Credentials | None = None
_flows: dict[str, InstalledAppFlow] = {}  # OAuth state -> flow waiting for its code
_code_state = ""


def _load() -> Credentials:
    try:
        raw = keyring.get_password(SERVICE, USER)
    except KeyringError as exc:
        raise RuntimeError(tr("Il portachiavi di sistema non risponde", "The system keyring is not available")) from exc
    if not raw:
        raise NotLoggedIn(tr("Accesso Google non ancora effettuato", "Not signed in to Google yet"))
    creds = Credentials.from_authorized_user_info(json.loads(raw))
    try:
        creds.refresh(Request())
    except RefreshError as exc:
        raise NotLoggedIn(tr("Accesso Google scaduto, accedi di nuovo", "Google sign-in expired, sign in again")) from exc
    return creds


def credentials() -> Credentials:
    global _creds
    with _lock:
        if _creds is None:
            _creds = _load()
        return _creds


def session(with_project: bool = True) -> AuthorizedSession:
    """A new authorized session (requests sessions are not shared across threads)."""
    s = AuthorizedSession(credentials())
    if with_project and CONFIG["quota_project"]:
        s.headers["x-goog-user-project"] = CONFIG["quota_project"]
    return s


def _new_flow(redirect: str, **extra: str) -> tuple[str, str]:
    client = json.loads(resources.files("colab_cli").joinpath("oauth_config.json").read_text())
    flow = InstalledAppFlow.from_client_config(client, SCOPES)
    flow.redirect_uri = redirect
    url, state = flow.authorization_url(prompt="consent", access_type="offline", **extra)
    with _lock:
        _flows[state] = flow
    return url, state


def begin_login() -> dict[str, str]:
    """Two consent pages: one comes back to this app by itself, one shows a code to paste."""
    global _code_state
    with _lock:
        _flows.clear()
    url, _ = _new_flow(f"http://127.0.0.1:{CONFIG['panel_port']}/oauth")
    code_url, _code_state = _new_flow(CODE_PAGE, token_usage="remote")
    return {"url": url, "codeUrl": code_url}


def finish_login(code: str, state: str | None = None) -> None:
    """Exchange the code. An unknown state means the request was not started here."""
    global _creds
    with _lock:
        flow = _flows.get(_code_state if state is None else state)
    if flow is None:
        raise RuntimeError(tr("Accesso non più valido, ricomincia dall'app", "This sign-in is no longer valid, start again from the app"))
    flow.oauth2session.scope = None  # accept partial consent, checked right below
    granted = flow.fetch_token(code=code.strip()).get("scope") or []
    granted = granted.split() if isinstance(granted, str) else granted
    if not all(s in granted for s in SCOPES[2:]):
        raise RuntimeError(tr("Mancano dei permessi: ripeti l'accesso e lascia selezionate tutte le voci",
                              "Some permissions are missing: sign in again and keep every box ticked"))
    flow.oauth2session.scope = granted
    creds = flow.credentials
    try:
        keyring.set_password(SERVICE, USER, creds.to_json(strip=["token", "expiry"]))
    except KeyringError as exc:
        raise RuntimeError(tr("Il portachiavi di sistema non risponde", "The system keyring is not available")) from exc
    with _lock:
        _creds = creds
        _flows.clear()


def expired() -> bool:
    """True only when Google refuses the sign-in kept here, not when the network is missing."""
    global _creds
    with _lock:
        _creds = None
    try:
        credentials()
        return False
    except NotLoggedIn:
        return True
    except Exception:
        return False


def logout() -> None:
    global _creds
    with _lock:
        _creds = None
        _flows.clear()
    try:
        keyring.delete_password(SERVICE, USER)
    except KeyringError:
        pass


def account_email() -> str:
    r = session(with_project=False).get("https://www.googleapis.com/oauth2/v2/userinfo", timeout=15)
    return r.json().get("email", "") if r.ok else ""
