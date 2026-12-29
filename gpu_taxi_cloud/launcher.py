"""Start the backend without a console and open the dashboard as an app window."""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

from . import __version__
from .config import CONFIG, DATA_DIR, ROOT, tr

URL = f"http://127.0.0.1:{CONFIG['panel_port']}/"


def running_version() -> str:
    """Version of the app that is answering, or an empty string."""
    try:
        with urllib.request.urlopen(URL + "api/ping", timeout=1.5) as r:
            info = json.load(r)
            return info["version"] if info.get("app") == "gpu-taxi-cloud" else ""
    except Exception:
        return ""


def is_up() -> bool:
    return bool(running_version())


def close_old_version() -> None:
    """After an update the old backend is still running. It refuses to close while a GPU is on: then it stays."""
    if running_version() in ("", __version__):
        return
    request = urllib.request.Request(URL + "api/quit", b"{}", {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=5).close()
    except OSError:
        return
    for _ in range(40):
        if not is_up():
            return
        time.sleep(0.25)


def start_backend() -> bool:
    exe = pathlib.Path(sys.executable)
    if os.name == "nt" and exe.with_name("pythonw.exe").exists():
        exe = exe.with_name("pythonw.exe")
    kwargs: dict = {"start_new_session": True}
    if os.name == "nt":
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_DIR / "app.log", "w", encoding="utf-8") as log:
        proc = subprocess.Popen([str(exe), "-X", "utf8", str(ROOT / "taxi.py"), "serve"], cwd=ROOT,
                                stdin=subprocess.DEVNULL, stdout=log, stderr=log, **kwargs)
    # It exits at once when another copy is starting, as after two double clicks: that copy will answer soon.
    deadline, exited = time.monotonic() + 30, False
    while time.monotonic() < deadline:
        if is_up():
            return True
        if not exited and proc.poll() is not None:
            exited, deadline = True, time.monotonic() + 15
        time.sleep(0.25)
    return False


def open_window() -> None:
    names = ["msedge", "google-chrome", "chromium", "chrome"]
    paths = [shutil.which(n) for n in names]
    if os.name == "nt":
        for base in filter(None, (os.environ.get(v) for v in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"))):
            paths += [rf"{base}\Microsoft\Edge\Application\msedge.exe", rf"{base}\Google\Chrome\Application\chrome.exe"]
    elif sys.platform == "darwin":
        paths.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    for path in paths:
        if path and os.path.exists(path):
            subprocess.Popen([path, f"--app={URL}", "--window-size=1180,800"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    webbrowser.open(URL)


def show_error(text: str) -> None:
    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, "GPU Taxi Cloud", 0x10)
    else:
        print(text, file=sys.stderr)


def launch() -> int:
    close_old_version()
    if not is_up() and not start_backend():
        show_error(tr(
            f"GPU Taxi Cloud non si è avviato: controlla che le porte {CONFIG['panel_port']} e {CONFIG['llm_port']} siano libere\n\nDettagli in {DATA_DIR / 'app.log'}",
            f"GPU Taxi Cloud did not start: check that ports {CONFIG['panel_port']} and {CONFIG['llm_port']} are free\n\nDetails in {DATA_DIR / 'app.log'}"))
        return 1
    open_window()
    return 0
