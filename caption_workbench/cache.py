"""Media checkpoints. Projects, models and language memory are never cleanup targets."""
import json
import re
import stat
import time
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryFile


def default_root(store):
    return store.path.with_name(store.path.name + ".artifacts")


def settings(store):
    with store._transaction(write=False) as db:
        row = db.execute("SELECT directory, days FROM cache_settings WHERE id=1").fetchone()
    return (Path(row[0]), row[1]) if row else (default_root(store), 0)


def configure(store, directory=None, reset=False, days=None):
    root, previous = settings(store)
    if reset:
        root = default_root(store)
    elif directory is not None:
        root = directory.resolve(strict=True) / "caption-workbench-cache"
    if days is None:
        days = previous
    if days not in (0, 7, 30, 90):
        raise ValueError("不支持的缓存保留天数")
    root.mkdir(parents=True, exist_ok=True)
    if root.resolve() != root:
        raise ValueError("请选择实际目录，不能使用缓存目录链接")
    with TemporaryFile(dir=root):
        pass
    with store._transaction() as db:
        db.execute("INSERT OR REPLACE INTO cache_settings VALUES (1, ?, ?)", (str(root), days))


def _files(store, row):
    if not re.fullmatch("[0-9a-f]{32}", row["id"]):
        return
    root = Path(json.loads(row["payload"]).get("cache_root") or default_root(store))
    if root != default_root(store) and (not root.is_absolute() or root.name != "caption-workbench-cache"):
        return
    folder = root / row["id"]
    if not folder.is_dir() or folder.resolve() != folder:
        return
    for name in ("audio.wav", "transcript.json"):
        file = folder / name
        with suppress(FileNotFoundError):
            meta = file.lstat()
            if stat.S_ISREG(meta.st_mode) and not getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                yield file, meta.st_size


def inspect_cache(store, *, clean=False, expired=False):
    root, days = settings(store)
    result = dict(directory=str(root), default=str(default_root(store)), days=days,
                  used=0, removable=0, freed=0, unavailable=0)
    if expired and not days:
        return result
    cutoff = time.time() - days * 86400
    with store._transaction(write=False) as db:
        jobs = db.execute("SELECT id, payload, status, updated_at FROM caption_jobs WHERE kind='media'").fetchall()
    for row in jobs:
        try:
            files = list(_files(store, row))
            done = row["status"] == "succeeded"
            if files and done and (clean or (expired and row["updated_at"] < cutoff)):
                # A retry may have started since we listed jobs. Serialize only the unlink.
                with store._transaction() as db:
                    current = db.execute("SELECT status, updated_at FROM caption_jobs WHERE id=?", (row["id"],)).fetchone()
                    if current and current["status"] == "succeeded" and current["updated_at"] == row["updated_at"]:
                        for path, size in _files(store, row):
                            path.unlink()
                            result["freed"] += size
                        with suppress(OSError):
                            files[0][0].parent.rmdir()
                        continue
            size = sum(size for _, size in files)
            result["used"] += size
            if done:
                result["removable"] += size
        except (OSError, RuntimeError):
            result["unavailable"] += 1
    return result
