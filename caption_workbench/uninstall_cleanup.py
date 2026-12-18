"""Remove app-managed files from custom model and cache locations on uninstall.

The Windows uninstaller calls this only when the user chooses to delete personal
files. Default model, component and user-data folders are removed by the
installer itself; this module only handles locations the user picked in the
app, which are recorded in ``model-storage.json`` and the jobs database. Only
subfolders created and managed by this app are removed, never the selected
root folders themselves.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

ENGINE_DIRS = ("faster-whisper", "whisper.cpp", "translation")
CACHE_DIR_NAME = "caption-workbench-cache"


def _absolute_dir(value):
    if not isinstance(value, str) or not value or "\0" in value:
        return None
    path = Path(value)
    if not path.is_absolute():
        return None
    try:
        resolved = path.resolve()
    except OSError:
        return None
    if resolved == resolved.parent:
        return None
    return resolved


def _is_reparse_point(path):
    try:
        if path.is_symlink() or os.path.islink(path):
            return True
        isjunction = getattr(os.path, "isjunction", None)
        return bool(isjunction and isjunction(path))
    except OSError:
        return True


def _remove_tree(path):
    try:
        if _is_reparse_point(path) or not path.is_dir():
            return
        shutil.rmtree(path, ignore_errors=True)
    except OSError:
        pass


def _custom_model_root(user_data):
    try:
        config = json.loads((user_data / "model-storage.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(config, dict):
        return None
    return _absolute_dir(config.get("directory"))


def _custom_cache_root(user_data):
    db_path = user_data / "caption-jobs.db"
    if not db_path.is_file():
        return None
    db = None
    try:
        db = sqlite3.connect(str(db_path))
        row = db.execute("SELECT directory FROM cache_settings WHERE id=1").fetchone()
    except sqlite3.Error:
        return None
    finally:
        if db is not None:
            db.close()
    root = _absolute_dir(row[0]) if row else None
    if root is None or root.name != CACHE_DIR_NAME:
        return None
    return root


def cleanup(user_data):
    root = _absolute_dir(user_data)
    if root is None or not root.is_dir():
        return
    model_root = _custom_model_root(root)
    if model_root is not None:
        for name in ENGINE_DIRS:
            _remove_tree(model_root / name)
    cache_root = _custom_cache_root(root)
    if cache_root is not None:
        _remove_tree(cache_root)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) == 1:
        try:
            cleanup(args[0])
        except Exception:
            # Uninstall must never fail because a best-effort cleanup did.
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
