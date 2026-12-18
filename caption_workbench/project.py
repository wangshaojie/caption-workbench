from __future__ import annotations

from contextlib import closing
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from . import review
from .subtitles import Cue

SCHEMA = 1


def create(path: Path, cues: list[Cue], pending: list[dict], reason: str, *, media: str | None = None,
           audio_track: int = 0, source_language: str | None = None) -> int:
    # Exclusive creation; never overwrite an existing project.
    with path.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE revisions (id INTEGER PRIMARY KEY, reason TEXT NOT NULL, snapshot TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            db.execute('CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            if media:
                bind_media(db, Path(media), audio_track)
            if source_language and source_language != "auto":
                db.execute("INSERT INTO metadata VALUES ('source_language', ?)", (source_language,))
            db.execute(f"PRAGMA user_version={SCHEMA}")
            return _insert(db, cues, pending, reason)
    except Exception:
        path.unlink(missing_ok=True)
        raise


def _insert(db, cues, pending, reason):
    payload = json.dumps({"schema_version": SCHEMA, "cues": [asdict(c) for c in cues], "pending": pending}, ensure_ascii=False)
    return db.execute("INSERT INTO revisions (reason, snapshot) VALUES (?, ?)", (reason, payload)).lastrowid


def connect(path: Path):
    if not path.is_file():
        raise ValueError(f"项目不存在：{path}")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
    if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA:
        db.close()
        raise ValueError("不支持的项目版本")
    return db


def read(db, revision: int | None = None):
    if revision is None:
        row = db.execute("SELECT id, snapshot FROM revisions ORDER BY id DESC LIMIT 1").fetchone()
    else:
        row = db.execute("SELECT id, snapshot FROM revisions WHERE id = ?", (revision,)).fetchone()
    if row is None:
        raise ValueError("找不到指定版本")
    version, raw = row
    data = json.loads(raw)
    return version, [Cue(**c) for c in data["cues"]], data.get("pending", [])


def edit(db, cue_id, *, text, lang, start, end, lock, dubbing=False):
    db.execute("BEGIN IMMEDIATE")
    _, cues, pending = read(db)
    c = next((c for c in cues if c.id == cue_id), None)
    if c is None:
        raise ValueError("找不到该字幕 ID")
    modifies_content = text is not None or start is not None or end is not None
    if c.locked and modifies_content and lock is not False:
        raise ValueError("这句已锁定；先解锁或加 --unlock")
    if dubbing and not lang:
        raise ValueError("--dubbing 必须指定 --lang")
    if lang and text is None:
        raise ValueError("--lang 必须与 --text 同时使用")
    if text is not None:
        if not text.strip():
            raise ValueError("字幕文本不能为空")
        if lang:
            target = c.dubbing if dubbing else c.translations
            changed = target.get(lang) != text
            target[lang] = text
            # Editing the translation itself settles the review of that language.
            if dubbing:
                review.resolve_dubbing(c, lang)
            else:
                review.resolve_translation(c, lang, changed=changed)
        else:
            if text != c.source:
                review.mark_source_changed(c)
            c.source = text
    if start is not None:
        c.start_ms = start
    if end is not None:
        c.end_ms = end
    if c.start_ms < 0 or c.end_ms <= c.start_ms:
        raise ValueError("时间轴必须满足 0 ≤ 开始 < 结束")
    if lock is not None:
        c.locked = lock
    return _insert(db, cues, pending, f"edit:{cue_id}")


def restore(db, revision):
    db.execute("BEGIN IMMEDIATE")
    _, cues, pending = read(db, revision)
    return _insert(db, cues, pending, f"restore:{revision}")


def resolve_line(db, line: int, start: int, end: int):
    db.execute("BEGIN IMMEDIATE")
    _, cues, pending = read(db)
    item = next((x for x in pending if x["line"] == line), None)
    if not item:
        raise ValueError("找不到指定待校对行")
    if start < 0 or end <= start:
        raise ValueError("时间轴必须满足 0 ≤ 开始 < 结束")
    if any(start < c.end_ms and end > c.start_ms for c in cues):
        raise ValueError("该时间段与现有字幕重叠")
    cues.append(Cue(start, end, item["text"]))
    return _insert(db, cues, [x for x in pending if x["line"] != line], f"resolve:{line}")


def _meta(db, key):
    # Projects produced by v0.1 intentionally have no metadata table.
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'metadata'").fetchone():
        return None
    item = db.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
    return item[0] if item else None


def media_source(db):
    return _meta(db, "media")


def source_language(db):
    return _meta(db, "source_language")


def audio_track(db):
    return int(_meta(db, "audio_track") or 0)


def _identity(path):
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def matches_media(db, path: Path) -> bool:
    known = media_source(db)
    if not known:
        return True
    # Legacy projects have a full path but no recorded size or modification time.
    stamp = _meta(db, "media_identity")
    return Path(known) == path.resolve() and (not stamp or stamp == _identity(path))


def bind_media(db, path: Path, track: int):
    path = path.resolve(strict=True)
    if not path.is_file() or track < 0:
        raise ValueError("请检查媒体文件和音轨")
    db.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    db.executemany("INSERT OR REPLACE INTO metadata VALUES (?, ?)", [
        ("media", str(path)), ("media_identity", _identity(path)), ("audio_track", str(track))
    ])
