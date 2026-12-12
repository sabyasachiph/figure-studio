"""Where Figure Studio keeps settings and scratch files, on macOS, Windows, and as a packaged app."""
from __future__ import annotations

import os
import sys
from pathlib import Path

DEV_ENV = Path("/Volumes/PyEnv")          # the developer setup on the user's SSD
MAIN_VENV_PYTHON = DEV_ENV / "venv/bin/python"


def is_frozen() -> bool:
    """True when running from the packaged app (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def app_bundle() -> Path | None:
    """The Figure Studio.app folder (macOS) or the install folder (Windows), when packaged."""
    if not is_frozen():
        return None
    exe = Path(sys.executable).resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent
    return exe.parent


def data_root() -> Path:
    """Folder for settings and scratch files.

    Packaged app on an external drive -> "Figure Studio data" next to the app (keeps the Mac disk clean);
    developer setup -> /Volumes/PyEnv; otherwise the normal per-user folder of the operating system.
    """
    bundle = app_bundle()
    if bundle is not None and sys.platform == "darwin" and str(bundle).startswith("/Volumes/"):
        return bundle.parent / "Figure Studio data"
    if bundle is None and DEV_ENV.exists():
        return DEV_ENV
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Figure Studio"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Figure Studio"
    return Path.home() / ".figstudio"


def config_dir() -> Path:
    env = os.environ.get("FIGSTUDIO_CONFIG")
    if env:
        return Path(env)
    root = data_root()
    return root / "config/figstudio" if root == DEV_ENV else root / "settings"


def cache_dir() -> Path:
    env = os.environ.get("FIGSTUDIO_CACHE")
    if env:
        return Path(env)
    root = data_root()
    return root / "tmp/figstudio-cache" if root == DEV_ENV else root / "cache"
