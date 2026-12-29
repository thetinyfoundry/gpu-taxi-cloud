"""Find or create the Google Cloud project that Colab's API needs.

The project only identifies who is calling. No billing account is ever linked.
"""

from __future__ import annotations

import re
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import auth
from .config import tr

PROJECTS = "https://cloudresourcemanager.googleapis.com/v1/"
SERVICE = "https://serviceusage.googleapis.com/v1/projects/{}/services/colaboratory.googleapis.com"
PREFIX = "gpu-taxi-"


class TermsNeeded(RuntimeError):
    """The account never used Google Cloud: its terms must be accepted in the browser."""


def _call(method: str, url: str, **kwargs: Any) -> dict[str, Any]:
    r = auth.session(with_project=False).request(method, url, timeout=40, **kwargs)
    if r.ok:
        return r.json() if r.content else {}
    try:
        message = r.json()["error"]["message"]
    except Exception:
        message = r.text[:300]
    if re.search(r"terms of service|\btos\b", message, re.IGNORECASE):
        raise TermsNeeded(message)
    raise RuntimeError(message[:400])


def _wait(url: str, op: dict[str, Any], seconds: int = 90) -> dict[str, Any]:
    end = time.monotonic() + seconds
    while not op.get("done"):
        if time.monotonic() > end:
            raise RuntimeError(tr("Google ci sta mettendo troppo, riprova tra un minuto", "Google is taking too long, try again in a minute"))
        time.sleep(1.5)
        op = _call("GET", url + op["name"])
    if op.get("error"):
        message = op["error"].get("message", "")
        raise (TermsNeeded if re.search(r"terms of service", message, re.IGNORECASE) else RuntimeError)(message)
    return op


def list_ids() -> list[str]:
    found = _call("GET", PROJECTS + "projects", params={"pageSize": 100, "filter": "lifecycleState:ACTIVE"}).get("projects", [])
    ids = [p["projectId"] for p in found if not p["projectId"].startswith("sys-")]
    return sorted(ids, key=lambda p: not p.startswith(PREFIX))


def is_enabled(project: str) -> bool:
    try:
        return _call("GET", SERVICE.format(project)).get("state") == "ENABLED"
    except Exception:
        return False


def find_ready() -> str:
    """A project of this account where Colab's API is already on, or an empty string."""
    ids = list_ids()[:30]
    with ThreadPoolExecutor(8) as pool:
        return next((p for p, ok in zip(ids, pool.map(is_enabled, ids)) if ok), "")


def create() -> str:
    pid = PREFIX + secrets.token_hex(4)
    _wait(PROJECTS, _call("POST", PROJECTS + "projects", json={"projectId": pid, "name": "GPU Taxi Cloud"}))
    return pid


def enable(project: str) -> None:
    _wait("https://serviceusage.googleapis.com/v1/", _call("POST", SERVICE.format(project) + ":enable", json={}))
