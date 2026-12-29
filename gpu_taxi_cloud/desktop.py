"""Find and open Unsloth Desktop. A web page cannot start a program, this app can."""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys

MAC_APPS = ("/Applications/Unsloth.app", "~/Applications/Unsloth.app")


def find() -> str:
    """Path of the installed app, or an empty string."""
    if os.name == "nt":
        import winreg

        try:  # the installer registers the unsloth: links with the full path of the program
            command = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, r"unsloth\shell\open\command")
        except OSError:
            return ""
        exe = command.split('"')[1] if command.startswith('"') else command.split(" ")[0]
        return exe if exe.lower().endswith(".exe") and os.path.isfile(exe) else ""
    if sys.platform == "darwin":
        return next((str(p) for p in (pathlib.Path(a).expanduser() for a in MAC_APPS) if p.is_dir()), "")
    return shutil.which("unsloth-studio") or ""


def launch() -> bool:
    """Start the app. When it is already running it brings its own window to the front."""
    path = find()
    if not path:
        return False
    if os.name == "nt":
        os.startfile(path)
    else:
        subprocess.Popen(["open", path] if sys.platform == "darwin" else [path], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True
