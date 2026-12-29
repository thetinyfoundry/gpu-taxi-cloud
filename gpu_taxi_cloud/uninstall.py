"""What uninstall-windows needs from the app: is a GPU on, close the app, forget the sign-in.

It deletes no files of the app: uninstall.ps1 does it after this program has ended.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import time
import urllib.request
from typing import Any

import keyring

from . import auth, colab
from .config import CONFIG, ROOT, remove_file

# Exit codes read by uninstall.ps1. Any other code means that this program could not run
DONE, KEPT_SIGN_IN = 20, 21  # KEPT: another copy of the app is installed and still needs it
GPU_ON, OTHER_GPU, UNKNOWN, STILL_OPEN, SIGN_IN_LEFT = 30, 31, 32, 33, 34
URL = f"http://127.0.0.1:{CONFIG['panel_port']}/api/"
CLOSE_S = 20


def ping() -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(URL + "ping", timeout=5) as r:
            info = json.load(r)
            return info if info.get("app") == "gpu-taxi-cloud" else None
    except (OSError, ValueError, http.client.HTTPException):
        return None


def running() -> dict[str, Any] | None:
    """The app that is open now, from this folder or from another one. An app in trouble still counts as open."""
    info = ping()
    if info is None:
        return None
    try:
        with urllib.request.urlopen(URL + "status", timeout=10) as r:
            status = json.load(r)
            return {"home": status.get("home"), "phase": status.get("phase")}
    except (OSError, ValueError, http.client.HTTPException):
        return {"home": info.get("home"), "phase": "unknown"}


def gpu(app: dict[str, Any] | None, another_copy: bool) -> int:
    """DONE when no GPU is on, otherwise the reason to stop."""
    if app and app.get("phase") in ("starting", "stopping"):
        return GPU_ON
    info = colab.read_state()
    try:
        live = [r.get("name", "") for r in colab.list_runtimes()]
        if info:
            if f"runtimes/{info['runtimeId']}" in live:
                return GPU_ON
            if info.get("op") and colab._still_open(info["op"]) or not colab.is_gone(info):  # it can still arrive
                return UNKNOWN
    except Exception:  # no network, or a sign-in that is missing or expired
        return UNKNOWN if info else DONE
    return OTHER_GPU if not another_copy and any(map(colab._is_ours, live)) else DONE


def close_app() -> bool:
    """Called only when no GPU is on, or when the user chose to go on anyway."""
    request = urllib.request.Request(URL + "quit", b'{"force": true}', {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=10).close()
    except (OSError, http.client.HTTPException):
        pass  # refused, or already closing: the check below decides
    end = time.monotonic() + CLOSE_S
    while time.monotonic() < end:
        if ping() is None:
            return True
        time.sleep(0.25)
    return False


def forget() -> int:
    auth.logout()
    for key in (colab.APP_KEY, colab.APP_KEY.with_name(colab.APP_KEY.name + ".pub")):
        remove_file(key)
    try:
        return SIGN_IN_LEFT if keyring.get_password(auth.SERVICE, auth.USER) else DONE
    except keyring.errors.KeyringError:
        return SIGN_IN_LEFT


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="taxi.py uninstall")
    parser.add_argument("--another-copy", action="store_true", help="the desktop icon opens another copy: keep the sign-in")
    parser.add_argument("--force", action="store_true", help="do not check the GPU")
    args = parser.parse_args(argv)
    app = running()
    if app and not app["home"]:
        return STILL_OPEN  # it does not say which folder it runs from
    mine = app is not None and os.path.normcase(app["home"]) == os.path.normcase(ROOT)
    another = args.another_copy or (app is not None and not mine)
    if not args.force and (found := gpu(app if mine else None, another)) != DONE:
        return found
    if mine and not close_app():
        return STILL_OPEN
    return KEPT_SIGN_IN if another else forget()
