"""Desktop-independent job stages."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import asdict
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import time
from typing import Any

from . import project
from .alignment import align_lines
from .subtitles import Cue, is_chinese, simplify_sources

MEDIA_STEPS = ("probe", "extract", "transcribe", "commit")


def _write_json(path: Path, content: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as fh:
            temporary = Path(fh.name)
            json.dump(content, fh, ensure_ascii=False)
        temporary.replace(path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def apply_transcription(db, new_cues, start: int, end: int, reason: str, *, media_path: Path | None = None):
    """Replace only wholly selected, unlocked and untranslated cues. Never erase manual work."""
    db.execute("BEGIN IMMEDIATE")
    prior = db.execute("SELECT id FROM revisions WHERE reason = ? ORDER BY id LIMIT 1", (reason,)).fetchone()
    if prior:
        return prior[0]
    if media_path is not None and not project.matches_media(db, media_path):
        raise ValueError("识别期间工程关联的视频已更换，原字幕未改动")
    _, cues, pending = project.read(db)
    # Cues amended by a human are guarded, even without an explicit lock.
    edited = {r[0][5:] for r in db.execute("SELECT reason FROM revisions WHERE reason LIKE 'edit:%'")}
    protected, replaceable = [], []
    for c in cues:
        if c.start_ms >= start and c.end_ms <= end and not (c.locked or c.translations or c.dubbing or c.id in edited):
            replaceable.append(c)
        else:
            protected.append(c)

    def overlaps(a, b):
        return a.start_ms < b.end_ms and b.start_ms < a.end_ms

    candidates = []
    for c in sorted(new_cues, key=lambda x: (x.start_ms, x.end_ms)):
        c.start_ms, c.end_ms = max(c.start_ms, start), min(c.end_ms, end)
        if c.start_ms >= c.end_ms or not c.source.strip():
            continue
        if any(overlaps(c, old) for old in protected) or (candidates and overlaps(c, candidates[-1])):
            continue
        candidates.append(c)
    if not candidates:
        raise ValueError("选区没有可替换的识别结果；原字幕未改动")
    # Keep older cues in parts of the selection where the model found no new speech.
    kept = protected + [old for old in replaceable if not any(overlaps(old, new) for new in candidates)]
    return project._insert(db, sorted(kept + candidates, key=lambda x: x.start_ms), pending, reason)


def _check_source(ctx, key):
    path = Path(ctx.payload[key])
    expected = ctx.payload.get(f"{key}_identity")
    if expected is not None and _identity(path) != expected:
        raise ValueError(f"输入文件已变化，需创建新任务：{path.name}")
    return path


def _identity(path: Path):
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]


def media_payload(project_file, media, script, start, end, **config):
    p, m = Path(project_file).resolve(), Path(media).resolve()
    if p == m or (script and Path(script).resolve() in (p, m)):
        raise ValueError("工程、视频和原稿必须是不同文件")
    if start is None and end is None:
        if p.exists():
            raise ValueError("工程已存在；局部重转录需提供起止时间")
    elif start is None or end is None or start < 0 or start >= end or not p.is_file():
        raise ValueError("局部重转录需要现有工程与合法起止时间")
    elif script:
        raise ValueError("局部重转录不接受整篇原稿")
    if start is not None:
        with closing(project.connect(p)) as db:
            if not project.matches_media(db, m):
                raise ValueError("选区重转录必须使用该工程原视频")
    if not p.parent.is_dir():
        raise ValueError("工程所在目录不存在")
    s = Path(script).resolve() if script else None
    result = dict(config, project=str(p), media=str(m), media_identity=_identity(m),
                  start_ms=start, end_ms=end, script=str(s) if s else None)
    if s:
        result["script_identity"] = _identity(s)
    return result


@contextmanager
def _recognizer_slot(path: Path, check_cancelled):
    """Serialize model inference per queue, with a lock released on process exit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        if os.fstat(f.fileno()).st_size == 0:
            f.write(b"0")
            f.flush()
        if os.name == "nt":
            import msvcrt

            def acquire():
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)

            def release():
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            def acquire():
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)

            def release():
                fcntl.flock(f, fcntl.LOCK_UN)
        while True:
            check_cancelled()
            try:
                acquire()
                break
            except OSError as exc:
                if exc.errno not in (11, 13, 35, 36):
                    raise
                time.sleep(.2)
        try:
            check_cancelled()
            yield
        finally:
            release()


def media_handlers(assets: Path, *, lock_dir: Path | None = None):
    from . import media

    def folder(ctx):
        if not ctx.job_id.replace("-", "").isalnum() or len(ctx.job_id) > 100:
            raise ValueError("任务 ID 不合法")
        d = assets / ctx.job_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def probe(ctx):
        src = _check_source(ctx, "media")
        info = media.probe(src)
        if not info["has_audio"]:
            raise ValueError("媒体没有可转录的音轨")
        end = ctx.payload.get("end_ms")
        if end and info["duration_ms"] is not None and end > info["duration_ms"] + 50:
            raise ValueError("选区超过媒体时长")
        return info

    def extract(ctx):
        src = _check_source(ctx, "media")
        f = folder(ctx) / "audio.wav"
        temp = folder(ctx) / "audio-next.wav"
        temp.unlink(missing_ok=True)
        media.extract(src, temp, ctx.payload.get("start_ms"), ctx.payload.get("end_ms"),
                      audio_track=ctx.payload.get("audio_track", 0), cancel=ctx.cancelled)
        ctx.check_cancelled()
        temp.replace(f)
        return {"audio": str(f)}

    def transcribe(ctx):
        audio = Path(ctx.results["extract"]["audio"])
        if not audio.exists():
            raise ValueError("抽取的音频不存在，请从 extract 阶段重跑")
        p = ctx.payload
        with _recognizer_slot((lock_dir or assets) / ".recognizer.lock", ctx.check_cancelled):
            result = media.transcribe(audio, model=p["model"], language=p.get("language"),
                                      device=p["device"], engine=p["engine"],
                                      offset_ms=p.get("start_ms") or 0, cancel=ctx.cancelled,
                                      progress=ctx.report, initial_prompt=p.get("initial_prompt"))
        from .language_work import segment_words
        native = result["cues"]
        words = result["words"]
        # Avoid discarding any provider segment that lacks word-level timing.
        covered = 0
        wi = 0
        for cue in native:
            while wi < len(words) and words[wi]["end_ms"] <= cue.start_ms:
                wi += 1
            if wi < len(words) and words[wi]["start_ms"] < cue.end_ms:
                covered += 1
        # Persist native output for reproducibility; optimized cues are what operators see.
        # Some decoders emit zero-duration tokens, including real characters
        # and punctuation, which cannot be used as timed words. Prefer the
        # complete segment text whenever the timed tokens lost content.
        complete = not native or "".join("".join(c.source.split()) for c in native) == "".join(
            "".join(word["text"].split()) for word in words)
        # Keep meaningful decoder boundaries when there is no audible gap.
        starts = {c.start_ms for c in native[1:] if c.end_ms-c.start_ms >= 600}
        cut = segment_words(words, segment_starts=starts) if words and complete and covered == len(native) else []
        raw_cues = [asdict(c) for c in native]
        final = cut or native
        # Convert complete sentences after segmentation so phrases may span tokens.
        language = p.get("language")
        if is_chinese(result.get("language") if language in (None, "", "auto") else language):
            simplify_sources(final)
        data = dict(result, raw_cues=raw_cues, cues=[asdict(c) for c in final])
        if not data["cues"] and not data["words"]:
            raise ValueError("未识别到语音")
        ctx.check_cancelled()
        artifact = folder(ctx) / "transcript.json"
        _write_json(artifact, data)
        return {"transcript": str(artifact), "cues": len(data["cues"]), "language": data.get("language")}

    def commit(ctx):
        _check_source(ctx, "media")
        artifact = Path(ctx.results["transcribe"]["transcript"])
        data = json.loads(artifact.read_text(encoding="utf-8"))
        p = ctx.payload
        dest = Path(p["project"])
        cues, pending = [Cue(**c) for c in data["cues"]], []
        if p.get("script"):
            text = _check_source(ctx, "script").read_text(encoding="utf-8-sig")
            cues, pending = align_lines(text, data["words"])
        reason = f"media:{ctx.job_id}"
        ctx.check_cancelled()
        if p.get("start_ms") is not None:
            with closing(project.connect(dest)) as db, db:
                revision = apply_transcription(db, cues, p["start_ms"], p["end_ms"], reason,
                                               media_path=Path(p["media"]))
        elif dest.exists():
            with closing(project.connect(dest)) as db:
                prior = db.execute("SELECT id FROM revisions WHERE reason = ?", (reason,)).fetchone()
                if not prior:
                    raise ValueError("工程已存在，未覆盖")
                revision = prior[0]
        else:
            language = p.get("language")
            if not language or language == "auto":
                language = data.get("language")
            revision = project.create(dest, cues, pending, reason, media=p["media"],
                                      audio_track=p.get("audio_track", 0), source_language=language)
        return {"project": str(dest), "revision": revision, "cues": len(cues), "pending": len(pending),
                "media": p["media"], "transcript": str(artifact)}

    return dict(probe=probe, extract=extract, transcribe=transcribe, commit=commit)
