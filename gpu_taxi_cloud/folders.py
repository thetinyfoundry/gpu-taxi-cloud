"""Folders where this computer may already keep GGUF models.

Only names are read. Colab downloads the model from Hugging Face by itself:
nothing is uploaded from this computer.
"""

from __future__ import annotations

import json
import os
import pathlib
import sqlite3
from contextlib import closing

from .config import CONFIG, load_json


def _env_path(*names: str) -> pathlib.Path | None:
    value = next((v for n in names if (v := os.environ.get(n, "").strip())), "")
    return pathlib.Path(value).expanduser() if value else None


def _hugging_face() -> list[pathlib.Path]:
    cache = (_env_path("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "huggingface"
    return [p for p in (_env_path("HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE"), _env_path("HF_HOME"), cache) if p]


def _unsloth() -> list[pathlib.Path]:
    """Folders chosen in Unsloth's settings. Its database is opened read-only."""
    home = _env_path("UNSLOTH_STUDIO_HOME", "STUDIO_HOME") or pathlib.Path.home() / ".unsloth" / "studio"
    db = home / "studio.db"
    if not db.is_file():
        return []
    found: list[str] = []
    queries = ("SELECT value_json FROM app_settings WHERE key IN ('hugging_face_cache_home', 'hugging_face_download_homes')",
               "SELECT path FROM scan_folders")
    try:
        with closing(sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=2)) as con:
            for (value,) in con.execute(queries[0]).fetchall():
                value = json.loads(value)
                found += [value] if isinstance(value, str) else [v for v in value or [] if isinstance(v, str)]
            found += [path for (path,) in con.execute(queries[1]).fetchall()]
    except (sqlite3.Error, ValueError, TypeError, OSError):
        pass  # another version of Unsloth: the default folders still work
    return [pathlib.Path(v).expanduser() for v in found if v.strip()]


def lm_studio() -> list[pathlib.Path]:
    homes = [pathlib.Path.home() / ".lmstudio", pathlib.Path.home() / ".cache" / "lm-studio"]
    chosen = [load_json(h / "settings.json", {}).get("downloadsFolder") for h in homes]
    return [pathlib.Path(c) for c in chosen if isinstance(c, str) and c] + [h / "models" for h in homes]


def _existing(paths: list[pathlib.Path]) -> list[pathlib.Path]:
    seen: dict[str, pathlib.Path] = {}
    for p in paths:
        try:
            if p.is_dir():
                seen.setdefault(os.path.normcase(p.resolve()), p)
        except OSError:
            continue
    return list(seen.values())


def model_folders() -> list[pathlib.Path]:
    return _existing([*_hugging_face(), *_unsloth(), *lm_studio(), *map(pathlib.Path, CONFIG["model_folders"])])
