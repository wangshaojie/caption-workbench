from __future__ import annotations

from contextlib import closing
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import project, review
from .subtitles import render


def add_parsers(sub, language):
    p = sub.add_parser("probe", help="探测音视频")
    p.add_argument("media", type=Path)
    j = sub.add_parser("jobs", help="可恢复的媒体任务队列")
    j.add_argument("db", type=Path, help="独立于字幕工程的任务数据库")
    act = j.add_subparsers(dest="action", required=True)
    listing = act.add_parser("list")
    listing.add_argument("--limit", type=int)
    listing.add_argument("--offset", type=int, default=0)
    cache = act.add_parser("cache")
    cache.add_argument("--directory", type=Path)
    cache.add_argument("--reset", action="store_true")
    cache.add_argument("--days", type=int)
    cache.add_argument("--clean", action="store_true")
    cache.add_argument("--expired", action="store_true")
    a = act.add_parser("add")
    a.add_argument("project", type=Path)
    a.add_argument("media", type=Path)
    a.add_argument("--script", type=Path)
    a.add_argument("--model", help="模型路径或名称，默认使用本地 Tiny")
    a.add_argument("--engine", default="faster-whisper")
    a.add_argument("--language")
    a.add_argument("--device", default="cpu")
    a.add_argument("--start-ms", type=int)
    a.add_argument("--end-ms", type=int)
    a.add_argument("--audio-track", type=int, default=0)
    a.add_argument("--initial-prompt")
    for name in ("run", "get", "cancel", "retry"):
        s = act.add_parser(name)
        s.add_argument("id")
        if name == "retry":
            s.add_argument("--from-step")
    b = sub.add_parser("burn", help="用 FFmpeg 输出硬字幕或软字幕视频")
    b.add_argument("project", type=Path)
    b.add_argument("media", type=Path)
    b.add_argument("output", type=Path)
    b.add_argument("--lang", type=language)
    b.add_argument("--bilingual", action="store_true")
    b.add_argument("--strip-punctuation", action="store_true", help="去除原文和译文中的标点")
    b.add_argument("--soft", action="store_true")
    b.add_argument("--audio-track", type=int)
    b.add_argument("--all-audio", action="store_true")
    b.add_argument("--progress", action="store_true", help="在标准错误流输出 FFmpeg 进度")
    b.add_argument("--style", help="压制字幕样式 JSON")
    b.add_argument("--allow-pending", action="store_true")
    q = sub.add_parser("language", help="对选中字幕校正、翻译或生成配音稿")
    q.add_argument("project", type=Path)
    q.add_argument("action", choices=("translate", "correct"))
    q.add_argument("--lang", type=language)
    q.add_argument("--id", action="append", dest="ids")
    q.add_argument("--glossary", type=Path)
    q.add_argument("--variant", choices=("subtitles", "dubbing"), default="subtitles")
    q.add_argument("--provider", choices=("llm", "online", "offline"), default="llm")
    q.add_argument("--source", type=language, help="翻译原文语言，留空在本机自动检测")
    q.add_argument("--email", help="MyMemory 联系邮箱，填写后每日额度从 5,000 提高到 50,000 字符")
    q.add_argument("--model-dir", type=Path, help="离线翻译包所在目录")
    q.add_argument("--batch-size", type=int, help="覆盖每批条数，校正默认 10 条，大模型翻译默认 6 条")
    q.add_argument("--speed", choices=("stable", "balanced", "fast"), default="balanced",
                   help="AI 校正速度，默认 balanced")
    q.add_argument("--context-size", type=int, default=2)
    check = sub.add_parser("test-translation", help="使用固定示例检查翻译服务，不读写字幕工程")
    check.add_argument("--provider", choices=("llm", "online", "offline"), required=True)
    check.add_argument("--lang", type=language, required=True)
    check.add_argument("--email", help="MyMemory 联系邮箱，填写后每日额度从 5,000 提高到 50,000 字符")
    check.add_argument("--model-dir", type=Path)
    opt = sub.add_parser("optimize", help="从标准输入读取 JSON，预览或应用原文优化")
    opt.add_argument("project", type=Path)
    mode = opt.add_mutually_exclusive_group()
    mode.add_argument("--ai", action="store_true")
    mode.add_argument("--apply", action="store_true")
    opt.add_argument("--glossary", type=Path)
    q.add_argument("--resume", action="store_true", help="翻译时跳过已有同语种当前轨文本")
    s = sub.add_parser("layout", help="按最大行宽重新排版，不改起止时间")
    s.add_argument("project", type=Path)
    s.add_argument("--width", type=int, default=40)
    s.add_argument("--lang", type=language)


def _emit(item):
    print(json.dumps(item, ensure_ascii=False, indent=2))


def _run_jobs(a):
    from . import cache
    from .jobs import JobStore
    from .workflows import MEDIA_STEPS, media_handlers, media_payload

    store = JobStore(a.db)
    if a.action == "cache":
        if a.directory or a.reset or a.days is not None:
            cache.configure(store, a.directory, a.reset, a.days)
        _emit(cache.inspect_cache(store, clean=a.clean, expired=a.expired))
        return 0
    if a.action == "list":
        _emit(store.list(limit=a.limit, offset=a.offset))
        return 0
    if a.action == "add":
        if a.audio_track < 0:
            raise ValueError("音轨编号不能是负数")
        payload = media_payload(a.project, a.media, a.script, a.start_ms, a.end_ms, model=a.model,
                                engine=a.engine, device=a.device, language=a.language,
                                audio_track=a.audio_track, initial_prompt=a.initial_prompt)
        payload["cache_root"] = str(cache.settings(store)[0])
        ident = store.create("media", payload, MEDIA_STEPS)
        _emit(store.get(ident))
        return 0
    if a.action == "run":
        default = cache.default_root(store)
        root = Path(store.get(a.id)["payload"].get("cache_root") or default)
        result = store.run(a.id, media_handlers(root, lock_dir=default))
    elif a.action == "get":
        result = store.get(a.id)
    elif a.action == "cancel":
        result = store.cancel(a.id)
    else:
        result = store.retry(a.id, a.from_step)
    _emit(result)
    return 2 if a.action == "run" and result["status"] in ("failed", "cancelled") else 0


def _run_burn(a):
    from . import media

    if a.media.resolve() == a.output.resolve():
        raise ValueError("输出不得覆盖源视频")
    with closing(project.connect(a.project)) as db:
        if not project.matches_media(db, a.media):
            raise ValueError("视频与工程记录不一致或已被替换，请重新关联视频后再导出")
        track = project.audio_track(db) if a.audio_track is None else a.audio_track
        _, cues, pending = project.read(db)
    if pending and not a.allow_pending:
        raise ValueError("有未校对的原稿行，请先处理")
    if not cues:
        raise ValueError("没有可导出的字幕")
    marker = os.environ.get("CAPTION_EXPORT_CANCEL")
    cancel = Path(marker).exists if marker else None
    if a.all_audio or (a.style and not a.soft):
        streams = media.probe(a.media, cancel=cancel)["streams"]
        audio_count = sum(s.get("codec_type") == "audio" for s in streams)
        if track < 0 or track >= max(1, audio_count):
            raise ValueError("找不到所选音轨，请重新选择")
    with TemporaryDirectory(prefix="caption-render-") as td:
        extension = "srt" if a.soft else "ass"
        width = 1920
        if a.style and not a.soft:
            # Keep line wrapping proportional on portrait and other non-16:9 video.
            video = next((s for s in streams
                          if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
            if not video or not video.get("height") or not video.get("width"):
                raise ValueError("压制字幕需要包含画面的视频")
            w, h = video["width"], video["height"]
            if any(int(s.get("rotation", 0)) % 180 == 90 for s in video.get("side_data_list", [])):
                w, h = h, w
            width = max(1, round(1080 * w / h))
        content = render(cues, extension, a.lang, a.bilingual, style=a.style, play_width=width,
                         strip_punctuation=a.strip_punctuation)
        temp = Path(td) / ("subtitles." + extension)
        temp.write_text(content, encoding="utf-8")
        export = media.mux_subtitles if a.soft else media.burn
        export(a.media, temp, a.output, progress_stream=sys.stderr if a.progress else None,
               cancel=cancel, audio_track=track, all_audio=a.all_audio)
    _emit({"output": str(a.output), "mode": "soft" if a.soft else "hard"})
    return 0


def _test_translation(a):
    from time import perf_counter
    from .language_work import LanguageError, Provider, run_language
    from .subtitles import Cue
    from .translation import translator

    source, sample = ("zh", "你好世界") if a.lang.split("-")[0] == "en" else ("en", "Hello world")
    cues = [Cue(0, 1000, sample, id="sample")]
    start = perf_counter()
    try:
        if a.provider == "llm":
            provider = Provider(os.getenv("CAPTION_LLM_BASE_URL", ""), os.getenv("CAPTION_LLM_MODEL", ""),
                                timeout=20, retries=0)
        else:
            provider = translator(a.provider, source, a.lang, cues, a.model_dir, email=a.email)
        # No project, translation memory or user-supplied text. Exercise the
        # normal request format and subtitle validation, even for a single cue.
        result = run_language(cues, provider=provider, mode="translate", language=a.lang,
                              context_size=0, adaptive=False)
        payload = {"original": sample, "translated": result[0].translations[a.lang]}
    except LanguageError as error:
        payload = {"error": str(error)}
    _emit({**payload, "elapsedMs": round((perf_counter() - start) * 1000)})
    return 1 if "error" in payload else 0


def _llm_provider(mode):
    from .language_work import Provider

    endpoint = os.environ.get("CAPTION_LLM_BASE_URL", "")
    model = os.environ.get("CAPTION_LLM_MODEL", "")
    if not endpoint or not model:
        raise ValueError("请先配置 CAPTION_LLM_BASE_URL 和 CAPTION_LLM_MODEL")
    # Reasoning models need longer than a plain chat request. A timeout is
    # recovered by shrinking the batch, so a generous limit avoids extra calls.
    return Provider(endpoint, model, timeout=240 if mode in {"correct", "translate"} else 30)


def _language_progress(done, total, batch_size=None):
    detail = f" batch={batch_size}" if batch_size else ""
    print(f"{done}/{total}{detail}", file=sys.stderr, flush=True)


def _language_throttle(done, total, workers):
    print(f"{done}/{total} workers={workers}", file=sys.stderr, flush=True)


def _run_language(a):
    from .language_work import TranslationMemory, load_glossary, run_language

    if a.action == "translate" and not a.lang:
        raise ValueError("翻译需要 --lang")
    if a.action == "correct" and (a.lang or a.variant != "subtitles" or a.resume):
        raise ValueError("校正操作不接受翻译轨参数")
    mode = "dub" if a.variant == "dubbing" else a.action
    if a.provider != "llm" and (mode != "translate" or a.glossary):
        raise ValueError("AI 校正、配音稿和强制术语表需要自定义大模型")
    provider = _llm_provider(mode) if a.provider == "llm" else None
    gloss = load_glossary(a.glossary) if a.glossary else None
    with closing(project.connect(a.project)) as db:
        _, original, _ = project.read(db)
    selected = set(a.ids) if a.ids else {c.id for c in original}
    if missing := selected - {c.id for c in original}:
        raise ValueError(f"字幕 ID 不存在：{', '.join(sorted(missing))}")
    if a.resume:
        selected -= {c.id for c in original if (c.dubbing if mode == "dub" else c.translations).get(a.lang)}
    before = {c.id: c for c in original}
    revision = None
    applied = 0
    conflicts = set()

    def persist(batch):
        nonlocal revision, applied
        with closing(project.connect(a.project)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _, now, pending = project.read(db)
            present = {c.id: c for c in now}
            changed = 0
            reviewed = 0
            for c in batch:
                if c.id not in selected or c.id not in before:
                    continue
                seed = before[c.id]
                current = present.get(c.id)
                if (a.action == "correct" and current and current.source == c.source
                        and current.source != seed.source):
                    continue
                if not current or current.locked or current.source != seed.source:
                    conflicts.add(c.id)
                    continue
                if a.action == "correct":
                    if c.source != seed.source:
                        current.source = c.source
                        if review.mark_source_changed(current):
                            reviewed += 1
                        changed += 1
                else:
                    dst = current.dubbing if mode == "dub" else current.translations
                    baseline = seed.dubbing if mode == "dub" else seed.translations
                    output = c.dubbing if mode == "dub" else c.translations
                    text = output.get(a.lang)
                    if dst.get(a.lang) not in (baseline.get(a.lang), text):
                        conflicts.add(c.id)
                        continue
                    if not text:
                        continue
                    previous = dst.get(a.lang)
                    if previous != text:
                        dst[a.lang] = text
                        changed += 1
                    # A settled translation clears its review mark even when the
                    # wording did not change.
                    if mode == "dub":
                        if review.resolve_dubbing(current, a.lang):
                            reviewed += 1
                    elif review.resolve_translation(current, a.lang, changed=previous != text):
                        reviewed += 1
            if changed or reviewed:
                revision = project._insert(db, now, pending, f"language:{mode}:{a.lang or 'source'}")
                applied += changed

    if selected:
        if provider is None:
            from .translation import translator
            provider = translator(a.provider, a.source, a.lang, original, a.model_dir, email=a.email)
        mem = TranslationMemory(a.project.with_name(a.project.name + ".memory.sqlite"))
        cancel = os.environ.get("CAPTION_LANGUAGE_CANCEL")
        # TranslationMemory checkpoints each validated batch for crash recovery.
        # Merge only the changed rows against the latest project, even on cancel
        # or quota failure. Never keep a project write lock during a request.
        completed = []
        try:
            run_language(original, provider=provider,
                         mode=mode, language=a.lang, cue_ids=selected, glossary=gloss, memory=mem,
                         batch_size=1 if a.provider == "online" else a.batch_size,
                         adaptive=a.provider == "llm", speed=a.speed, on_throttle=_language_throttle,
                         context_size=a.context_size if a.provider == "llm" else 0,
                         should_cancel=Path(cancel).exists if cancel else None,
                         on_batch=completed.extend,
                         on_progress=_language_progress, on_resize=_language_progress)
        finally:
            if completed:
                persist(completed)
    _emit({"revision": revision, "updated": applied, "skipped_conflicts": sorted(conflicts)})
    return 0


def _run_layout(a):
    from .layout import reflow
    if not 8 <= a.width <= 160:
        raise ValueError("--width 必须在 8 到 160 之间")
    with closing(project.connect(a.project)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        version, cues, pending = project.read(db)
        count = 0
        for c in cues:
            if c.locked:
                continue
            prior = c.source if not a.lang else c.translations.get(a.lang)
            if prior and (new := reflow(prior, a.width)) != prior:
                if not a.lang:
                    c.source = new
                else:
                    c.translations[a.lang] = new
                count += 1
        if count:
            version = project._insert(db, cues, pending, "layout")
    _emit({"revision": version, "updated": count})
    return 0


def _optimize(a):
    from .language_work import load_glossary
    from .optimization import apply_changes, suggest

    request = json.load(sys.stdin)
    if not isinstance(request, dict):
        raise ValueError("文本优化参数无效")
    with closing(project.connect(a.project)) as db, db:
        if a.apply:
            _emit(apply_changes(db, request.get("revision"), request.get("changes")))
            return 0
        revision, cues, _ = project.read(db)
    provider = _llm_provider("correct") if a.ai else None
    cancel = os.environ.get("CAPTION_LANGUAGE_CANCEL")
    partial = {}
    changes = suggest(cues, provider=provider, topic=request.get("topic",""), terms=request.get("terms"),
                      on_partial=partial.update,
                      speed=request.get("speed", "balanced"), on_throttle=_language_throttle,
                      only=request.get("only"), clean=request.get("clean",True),
                      should_cancel=Path(cancel).exists if cancel else None,
                      on_progress=_language_progress, on_resize=_language_progress,
                      glossary=load_glossary(a.glossary) if a.glossary else None)
    _emit({"revision":revision, "changes":changes, **({"partial": partial} if partial else {})})
    return 0


def extended_run(a):
    if a.command == "test-translation":
        return _test_translation(a)
    if a.command == "optimize":
        return _optimize(a)
    if a.command == "probe":
        from .media import probe
        _emit(probe(a.media))
        return 0
    return {"jobs": _run_jobs, "burn": _run_burn, "language": _run_language, "layout": _run_layout}[a.command](a)
