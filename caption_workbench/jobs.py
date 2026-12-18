"""Durable SQLite job runner independent of the desktop and CLI.

A step result and its completion flag commit in one transaction. The runner
never commits results after losing its lease; steps which write files should
use atomic replacement and be safe to replay after an unclean shutdown.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sqlite3
import threading
import time
from typing import Any, Callable, Iterable, Mapping
from uuid import uuid4


# Media recognition is dominated by transcription; probe/extract/commit are brief.
_MEDIA_WEIGHTS = {"probe": .02, "extract": .05, "transcribe": .90, "commit": .03}


def _job_progress(kind: str, steps: list[dict]) -> float:
    if not steps:
        return 0.0
    weights = [(_MEDIA_WEIGHTS.get(s["name"], 1.0) if kind == "media" else 1.0) for s in steps]
    total = sum(weights)
    return sum(float(s["progress"]) * w for s, w in zip(steps, weights)) / total


class JobError(ValueError):
    """Invalid operation or missing job."""


class JobBusy(JobError):
    """Another worker owns an unexpired lease."""


class JobCancelled(Exception):
    """Cooperative interruption requested by the job owner."""


class LeaseLost(JobBusy):
    """The current worker is no longer allowed to write this job."""


def _encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _decode(value: str | None) -> Any:
    return None if value is None else json.loads(value)


def _check_stale_after(stale_after: float) -> None:
    if not math.isfinite(stale_after) or stale_after < .1:
        raise ValueError("stale_after must be finite and at least 0.1 seconds")


@dataclass
class StepContext:
    job_id: str
    payload: dict
    results: dict[str, Any]
    step: str
    _store: JobStore
    _lease: str

    def report(self, progress: float) -> None:
        """Report a fraction (0–1) for this step; progress never moves backwards."""
        if not math.isfinite(progress) or not 0 <= progress <= 1:
            raise ValueError("Step progress must be finite and within [0, 1]")
        self._store._report(self.job_id, self._lease, self.step, progress)

    def cancelled(self) -> bool:
        """Suitable for a subprocess poll callback; ownership loss aborts too."""
        return self._store._cancelled(self.job_id, self._lease)

    def check_cancelled(self) -> None:
        if self.cancelled():
            raise JobCancelled()


StepHandler = Callable[[StepContext], Any]


class JobStore:
    """Multi-process job storage. Pass a filename, not an in-memory database.

    Use a separate .db file from the caption project for efficient cleanup.
    Payloads, result values and exception messages are stored locally; do not
    include API credentials in them.
    """

    def __init__(self, path: str | Path):
        if str(path) == ":memory:":
            raise ValueError("JobStore requires a durable file")
        self.path = Path(path).resolve()
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS cache_settings (
                id INTEGER PRIMARY KEY CHECK(id=1), directory TEXT NOT NULL, days INTEGER NOT NULL
            )""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS caption_jobs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    lease TEXT,
                    heartbeat REAL,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    result TEXT,
                    error TEXT
                )""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS caption_job_steps (
                    job_id TEXT NOT NULL REFERENCES caption_jobs(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0,
                    result TEXT,
                    error TEXT,
                    PRIMARY KEY (job_id, position),
                    UNIQUE (job_id, name)
                )""")
            db.execute("CREATE INDEX IF NOT EXISTS caption_jobs_recent ON caption_jobs(created_at DESC, id)")

    @contextmanager
    def _transaction(self, *, write: bool = True):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
        except BaseException:
            db.rollback()
            raise
        else:
            db.commit()
        finally:
            db.close()

    @staticmethod
    def _row(db: sqlite3.Connection, job_id: str) -> sqlite3.Row:
        row = db.execute("SELECT * FROM caption_jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            raise JobError(f"Unknown job: {job_id}")
        return row

    @staticmethod
    def _snapshot(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
        steps = [dict(s) for s in db.execute("""
            SELECT name, status, progress, result, error
            FROM caption_job_steps WHERE job_id = ? ORDER BY position
        """, (row["id"],))]
        for step in steps:
            step["result"] = _decode(step["result"])
        return {
            "id": row["id"],
            "kind": row["kind"],
            "payload": _decode(row["payload"]),
            "status": row["status"],
            "progress": _job_progress(row["kind"], steps),
            "result": _decode(row["result"]),
            "error": row["error"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "cancel_requested": bool(row["cancel_requested"]),
            "steps": steps,
        }

    def create(
        self, kind: str, payload: dict, steps: Iterable[str], *, job_id: str | None = None
    ) -> str:
        if not isinstance(kind, str) or not kind.strip():
            raise ValueError("Job kind is required")
        if not isinstance(payload, dict):
            raise ValueError("Job payload must be an object")
        if isinstance(steps, (str, bytes)):
            raise ValueError("Job steps must be an ordered list")
        names = list(steps)
        if not names or any(not isinstance(n, str) or not n.strip() for n in names):
            raise ValueError("At least one named step is required")
        if len(set(names)) != len(names):
            raise ValueError("Step names must be unique within a job")
        if job_id is None:
            job_id = uuid4().hex
        elif not isinstance(job_id, str) or not job_id.strip():
            raise ValueError("Job ID must be a non-empty string")
        now = time.time()
        with self._transaction() as db:
            try:
                db.execute("""
                    INSERT INTO caption_jobs(id, kind, payload, status, created_at, updated_at)
                    VALUES (?, ?, ?, 'queued', ?, ?)
                """, (job_id, kind, _encode(payload), now, now))
            except sqlite3.IntegrityError as e:
                raise JobError(f"Job already exists: {job_id}") from e
            db.executemany("""
                INSERT INTO caption_job_steps(job_id, position, name, status)
                VALUES (?, ?, ?, 'queued')
            """, ((job_id, i, name) for i, name in enumerate(names)))
        return job_id

    def get(self, job_id: str) -> dict:
        with self._transaction(write=False) as db:
            return self._snapshot(db, self._row(db, job_id))

    def list(self, status: str | None = None, *, limit: int | None = None, offset: int = 0) -> list[dict]:
        if offset < 0 or (limit is not None and limit <= 0):
            raise ValueError("Invalid job page")
        with self._transaction(write=False) as db:
            query = "SELECT * FROM caption_jobs" + (" WHERE status = ?" if status is not None else "")
            params = [] if status is None else [status]
            rows = db.execute(query + " ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
                              [*params, -1 if limit is None else limit, offset])
            return [self._snapshot(db, row) for row in rows]

    @staticmethod
    def _lease_is_live(row: sqlite3.Row, stale_after: float, now: float) -> bool:
        return row["heartbeat"] is not None and now - row["heartbeat"] <= stale_after

    @staticmethod
    def _mark_cancelled(db: sqlite3.Connection, job_id: str, now: float) -> None:
        db.execute("""
            UPDATE caption_jobs SET status='cancelled', lease=NULL, heartbeat=NULL,
                   cancel_requested=1, updated_at=?
            WHERE id=?
        """, (now, job_id))
        db.execute("""
            UPDATE caption_job_steps SET status='cancelled'
            WHERE job_id=? AND status='running'
        """, (job_id,))

    def cancel(self, job_id: str, *, stale_after: float = 90) -> dict:
        _check_stale_after(stale_after)
        with self._transaction() as db:
            row = self._row(db, job_id)
            now = time.time()
            if row["status"] == "queued" or (
                row["status"] == "running" and not self._lease_is_live(row, stale_after, now)
            ):
                self._mark_cancelled(db, job_id, now)
            elif row["status"] == "running":
                db.execute("""
                    UPDATE caption_jobs SET cancel_requested=1, updated_at=? WHERE id=?
                """, (now, job_id))
            return self._snapshot(db, self._row(db, job_id))

    def retry(self, job_id: str, from_step: str | None = None, *, stale_after: float = 90) -> dict:
        _check_stale_after(stale_after)
        with self._transaction() as db:
            row = self._row(db, job_id)
            if row["kind"] == "media" and (row["status"] == "cancelled" or row["cancel_requested"]):
                raise JobError("识别已取消，请使用当前设置重新生成字幕")
            now = time.time()
            if row["status"] == "running" and self._lease_is_live(row, stale_after, now):
                raise JobBusy(f"Job is already running: {job_id}")
            first = db.execute("""
                SELECT MIN(position) FROM caption_job_steps
                WHERE job_id=? AND status != 'succeeded'
            """, (job_id,)).fetchone()[0]
            if from_step is not None:
                cursor = db.execute("""
                    SELECT position FROM caption_job_steps WHERE job_id=? AND name=?
                """, (job_id, from_step)).fetchone()
                if cursor is None:
                    raise JobError(f"Unknown step: {from_step}")
                if first is None or cursor[0] < first:
                    first = cursor[0]
            if first is None:
                raise JobError("All steps already succeeded; specify a starting step to redo")
            db.execute("""
                UPDATE caption_job_steps SET status='queued', progress=0, result=NULL, error=NULL
                WHERE job_id=? AND position>=?
            """, (job_id, first))
            db.execute("""
                UPDATE caption_jobs SET status='queued', cancel_requested=0, result=NULL, error=NULL,
                       lease=NULL, heartbeat=NULL, updated_at=? WHERE id=?
            """, (now, job_id))
            return self._snapshot(db, self._row(db, job_id))

    def _claim(self, job_id: str, lease: str, stale_after: float) -> bool:
        with self._transaction() as db:
            row = self._row(db, job_id)
            now = time.time()
            if row["status"] not in ("queued", "running"):
                return False
            if row["status"] == "running":
                if self._lease_is_live(row, stale_after, now):
                    raise JobBusy(f"Job is already running: {job_id}")
                if row["cancel_requested"]:
                    self._mark_cancelled(db, job_id, now)
                    return False
                db.execute("""
                    UPDATE caption_job_steps SET status='queued', progress=0, result=NULL, error=NULL
                    WHERE job_id=? AND status='running'
                """, (job_id,))
            db.execute("""
                UPDATE caption_jobs SET status='running', lease=?, heartbeat=?, updated_at=?
                WHERE id=?
            """, (lease, now, now, job_id))
            return True

    @staticmethod
    def _verify_lease(row: sqlite3.Row, lease: str, *, cancellation: bool = True) -> None:
        if row["lease"] != lease or row["status"] != "running":
            raise LeaseLost(f"Worker no longer owns job: {row['id']}")
        if cancellation and row["cancel_requested"]:
            raise JobCancelled()

    def _cancelled(self, job_id: str, lease: str) -> bool:
        with self._transaction(write=False) as db:
            row = self._row(db, job_id)
            return row["lease"] != lease or row["status"] != "running" or bool(row["cancel_requested"])

    def _heartbeat(self, job_id: str, lease: str, stop: threading.Event, period: float) -> None:
        while not stop.wait(period):
            try:
                with self._transaction() as db:
                    row = self._row(db, job_id)
                    self._verify_lease(row, lease, cancellation=False)
                    db.execute("UPDATE caption_jobs SET heartbeat=? WHERE id=?", (time.time(), job_id))
            except LeaseLost:
                return
            except sqlite3.Error:
                # A short SQLite availability issue can recover at the next tick.
                continue

    def _report(self, job_id: str, lease: str, step: str, progress: float) -> None:
        with self._transaction() as db:
            self._verify_lease(self._row(db, job_id), lease)
            wrote = db.execute("""
                UPDATE caption_job_steps SET progress=MAX(progress, ?)
                WHERE job_id=? AND name=? AND status='running'
            """, (progress, job_id, step))
            if not wrote.rowcount:
                raise JobError(f"Step is not running: {step}")
            now = time.time()
            db.execute("UPDATE caption_jobs SET heartbeat=?, updated_at=? WHERE id=?", (now, now, job_id))

    def _next_step(self, job_id: str, lease: str) -> str | None:
        with self._transaction() as db:
            self._verify_lease(self._row(db, job_id), lease)
            row = db.execute("""
                SELECT name FROM caption_job_steps
                WHERE job_id=? AND status != 'succeeded' ORDER BY position LIMIT 1
            """, (job_id,)).fetchone()
            now = time.time()
            if row is None:
                last = db.execute("""
                    SELECT result FROM caption_job_steps WHERE job_id=? ORDER BY position DESC LIMIT 1
                """, (job_id,)).fetchone()[0]
                db.execute("""
                    UPDATE caption_jobs SET status='succeeded', lease=NULL, heartbeat=NULL,
                           updated_at=?, result=? WHERE id=?
                """, (now, last, job_id))
                return None
            step = row[0]
            db.execute("""
                UPDATE caption_job_steps SET status='running', progress=0, result=NULL, error=NULL
                WHERE job_id=? AND name=?
            """, (job_id, step))
            db.execute("UPDATE caption_jobs SET heartbeat=?, updated_at=? WHERE id=?", (now, now, job_id))
            return step

    def _commit_step(self, job_id: str, lease: str, step: str, value: Any) -> None:
        encoded = _encode(value)
        with self._transaction() as db:
            self._verify_lease(self._row(db, job_id), lease)
            db.execute("""
                UPDATE caption_job_steps SET status='succeeded', progress=1, result=?, error=NULL
                WHERE job_id=? AND name=? AND status='running'
            """, (encoded, job_id, step))
            now = time.time()
            db.execute("UPDATE caption_jobs SET heartbeat=?, updated_at=? WHERE id=?", (now, now, job_id))

    def _fail(self, job_id: str, lease: str, error: Exception) -> None:
        with self._transaction() as db:
            row = self._row(db, job_id)
            self._verify_lease(row, lease, cancellation=False)
            now = time.time()
            if row["cancel_requested"] or isinstance(error, JobCancelled):
                self._mark_cancelled(db, job_id, now)
            else:
                info = f"{type(error).__name__}: {str(error)}"[:2000]
                db.execute("""
                    UPDATE caption_job_steps SET status='failed', error=?
                    WHERE job_id=? AND status='running'
                """, (info, job_id))
                db.execute("""
                    UPDATE caption_jobs SET status='failed', error=?, lease=NULL, heartbeat=NULL, updated_at=?
                    WHERE id=?
                """, (info, now, job_id))

    def run(
        self, job_id: str, handlers: Mapping[str, StepHandler], *, stale_after: float = 90
    ) -> dict:
        """Execute missing steps; return terminal status, retry failed jobs explicitly."""
        _check_stale_after(stale_after)
        lease = uuid4().hex
        if not self._claim(job_id, lease, stale_after):
            return self.get(job_id)
        stop = threading.Event()
        thread = threading.Thread(
            target=self._heartbeat, args=(job_id, lease, stop, min(5, stale_after / 3)), daemon=True
        )
        thread.start()
        try:
            state = self.get(job_id)
            results = {s["name"]: s["result"] for s in state["steps"] if s["status"] == "succeeded"}
            while (step := self._next_step(job_id, lease)) is not None:
                try:
                    handler = handlers[step]
                except KeyError:
                    raise JobError(f"No handler registered for step: {step}") from None
                # Every step sees the original request and committed prior values.
                ctx = StepContext(job_id, _decode(_encode(state["payload"])),
                                  _decode(_encode(results)), step, self, lease)
                ctx.check_cancelled()
                value = handler(ctx)
                self._commit_step(job_id, lease, step, value)
                results[step] = value
        except LeaseLost:
            raise
        except KeyboardInterrupt:
            self._fail(job_id, lease, JobCancelled())
            raise
        except Exception as e:
            self._fail(job_id, lease, e)
        finally:
            stop.set()
            thread.join(timeout=1)
        return self.get(job_id)
