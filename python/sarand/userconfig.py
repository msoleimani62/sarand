"""Persisted, cross-platform user configuration for sarand.

A small JSON file in the OS-appropriate config directory, read on
every run and writable via ``sarand --set-output-dir``.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from sarand.utils.fs import atomic_write_text

CONFIG_FILE_NAME = "config.json"


def get_config_dir() -> Path:
    """Return the OS-appropriate config directory for sarand.

    - Linux:   $XDG_CONFIG_HOME/sarand or ~/.config/sarand
    - macOS:   ~/Library/Application Support/sarand
    - Windows: %APPDATA%/sarand
    """
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    return base / "sarand"


def get_config_path() -> Path:
    return get_config_dir() / CONFIG_FILE_NAME


def load_persisted_config() -> dict[str, Any]:
    """Load the persisted config file. Never raises -- a broken/missing
    config file must not block a normal run.

    Undecodable bytes, invalid JSON and a root that is not an object all give an
    empty config (SAR-12).
    """
    path = get_config_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def persisted_output_dir() -> str | None:
    """The saved `output_dir`, or None when it is absent or not a non-empty string.

    A value of another type (a number, a list, null) is ignored instead of crashing
    the run when it is turned into a path (SAR-12).
    """
    value = load_persisted_config().get("output_dir")
    if isinstance(value, str) and value.strip():
        return value
    return None


def save_persisted_config(updates: dict[str, Any]) -> Path:
    """Merge ``updates`` into the persisted config file and save it.

    The file is replaced atomically, so a failed save keeps the previous config.
    """
    path = get_config_path()
    current = load_persisted_config()
    current.update(updates)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(current, indent=2, ensure_ascii=False))
    return path
