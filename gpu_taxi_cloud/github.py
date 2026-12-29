"""Stars and new versions, read from GitHub's public API. Nothing about the user is sent."""

from __future__ import annotations

import re
import time
from typing import Any

import requests

from . import ISSUES, REPOSITORY, __version__
from .config import CONFIG

API = f"https://api.github.com/repos/{REPOSITORY}"
EVERY_S = 6 * 3600
SHOW_FROM = 10  # a very small number says nothing about the app


def number(version: str) -> tuple[Any, ...]:
    """Versions in order: 1.2.0-beta, 1.2.0-beta.2, 1.2.0, 1.10.0."""
    found = re.search(r"(\d+(?:\.\d+)*)(?:[ ._-]*(alpha|beta|rc)[ ._-]*(\d*))?", version, re.IGNORECASE)
    if not found:
        return ()
    parts = [int(n) for n in found[1].split(".")]
    stage = ["alpha", "beta", "rc"].index(found[2].lower()) if found[2] else 3
    return (*(parts + [0, 0, 0])[:3], stage, int(found[3] or 1))


class GitHub:
    def __init__(self) -> None:
        self.stars: int | None = None
        self.newer = ""
        self.next = 0.0

    def update(self) -> None:
        """Quietly keep the last known numbers when GitHub does not answer."""
        if not CONFIG["github"] or time.time() < self.next:
            return
        self.next = time.time() + EVERY_S
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "gpu-taxi-cloud"}
        try:
            repo = requests.get(API, headers=headers, timeout=10)
            if repo.ok:
                self.stars = int(repo.json().get("stargazers_count") or 0)
            releases = requests.get(f"{API}/releases", params={"per_page": 5}, headers=headers, timeout=10)
            if releases.ok:
                tags = [r["tag_name"] for r in releases.json() if not r.get("draft")]
                latest = max(tags, key=number, default="")
                self.newer = latest if number(latest) > number(__version__) else ""
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass

    def snapshot(self) -> dict[str, Any]:
        on = CONFIG["github"]
        return {"on": on, "url": f"https://github.com/{REPOSITORY}", "issues": ISSUES,
                "stars": self.stars if on and (self.stars or 0) >= SHOW_FROM else None, "newer": self.newer if on else ""}
