"""Local configuration, paths and language helper.

Everything specific to one installation lives in ``taxi_config.json`` and in the
``data/`` folder. Both are git-ignored: the source code stays neutral.
"""

from __future__ import annotations

import json
import locale
import os
import pathlib
import re
import threading
import time
from typing import Any, Callable

PACKAGE_DIR = pathlib.Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent
CONFIG_FILE = pathlib.Path(os.environ.get("GPU_TAXI_CONFIG") or ROOT / "taxi_config.json")
DATA_DIR = pathlib.Path(os.environ.get("GPU_TAXI_DATA") or ROOT / "data")
STATE_FILE = DATA_DIR / "runtime.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
HISTORY_FILE = DATA_DIR / "history.json"
RATES_FILE = DATA_DIR / "rates.json"
SSH_LOG = DATA_DIR / "ssh.log"

DEFAULTS: dict[str, Any] = {
    "quota_project": "",
    "language": "auto",
    "universal_alias": "GPU Taxi Cloud",
    "client_name": "Unsloth Desktop",
    "client_url": "http://127.0.0.1:8888/",
    "onboarded": False,
    "client_connected": False,
    "panel_port": 8099,
    "llm_port": 8091,
    "tunnel_port": 18092,
    "ssh_key": "",
    "model_folders": [],
    "github": True,
    "runtime_prefix": "gputaxi-",
    "adopt_prefixes": ["gputaxi-"],
}

PROJECT_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
_file_lock = threading.RLock()


def load_json(path: pathlib.Path, default: Any) -> Any:
    with _file_lock:
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))  # editors may add a BOM
        except (OSError, ValueError):
            return default


def _patiently(change: Callable[[], Any]) -> None:
    """Windows refuses to replace or delete a file while an antivirus or a backup is reading it."""
    for attempt in range(20):
        try:
            change()
            return
        except PermissionError:
            if attempt == 19:
                raise
            time.sleep(0.05)


def save_json(path: pathlib.Path, data: Any) -> None:
    """Write atomically, so a crash never leaves a half-written file."""
    with _file_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        _patiently(lambda: os.replace(tmp, path))


def remove_file(path: pathlib.Path) -> None:
    with _file_lock:
        _patiently(lambda: path.unlink(missing_ok=True))


CONFIG: dict[str, Any] = {**DEFAULTS, **load_json(CONFIG_FILE, {})}


def update_config(**changes: Any) -> None:
    CONFIG.update(changes)
    save_json(CONFIG_FILE, CONFIG)


def language() -> str:
    lang = CONFIG["language"]
    if lang in ("it", "en"):
        return lang
    code = (os.environ.get("LANG") or locale.getlocale()[0] or "").lower()
    return "it" if code.startswith("it") else "en"


def tr(it: str, en: str) -> str:
    return it if language() == "it" else en
