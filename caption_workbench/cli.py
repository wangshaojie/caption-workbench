from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import re
import sqlite3
import sys

from . import __version__, project, review
from .alignment import align_lines
from .commands import add_parsers, extended_run
from .subtitles import check, parse_subtitles, plain_text, render


def language(value):
    if not re.fullmatch(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*", value):
        raise argparse.ArgumentTypeError("使用类似 en 或 zh-Hans 的语言代码")
    return value.lower()


def parser():
    p = argparse.ArgumentParser(prog="caption-workbench", description="本地字幕工程工具")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    def cmd(name, help):
        s = sub.add_parser(name, help=help)
        s.add_argument("project", type=Path, help="SQLite 工程文件路径")
        return s
    i = cmd("import", "导入 SRT/VTT 并创建工程")
    i.add_argument("input", type=Path)
    a = cmd("align", "用带时间戳的词对齐原稿，每行一句")
    a.add_argument("script", type=Path)
    a.add_argument("words", type=Path)
    a.add_argument("--min-coverage", type=float, default=.8)
    view = cmd("show", "查看当前版本字幕及待校对行（JSON）")
    view.add_argument("--media", type=Path)
    binding = cmd("media-link", "核对或重新关联工程媒体")
    binding.add_argument("media", type=Path)
    binding.add_argument("--bind", action="store_true")
    binding.add_argument("--audio-track", type=int, default=0)
    view.add_argument("--with-plain-text", action="store_true", help="附加去除标点的原文和译文供预览")
    cmd("detect-language", "读取识别语言，缺失时在本机检测字幕语言")
    cmd("simplify", "将未锁定的原文转为简体中文")
    cmd("history", "查看版本记录")
    e = cmd("edit", "通过稳定 ID 修改一条字幕")
    e.add_argument("id")
    e.add_argument("--text")
    e.add_argument("--lang", type=language, help="填写译文，不传则编辑原文")
    e.add_argument("--dubbing", action="store_true", help="修改配音稿，而不是译文")
    e.add_argument("--start-ms", type=int)
    e.add_argument("--end-ms", type=int)
    lock = e.add_mutually_exclusive_group()
    lock.add_argument("--lock", dest="lock", action="store_true", default=None)
    lock.add_argument("--unlock", dest="lock", action="store_false")
    fix = cmd("resolve", "手工为未匹配原稿行指定起止时间")
    fix.add_argument("line", type=int)
    fix.add_argument("start_ms", type=int)
    fix.add_argument("end_ms", type=int)
    g = cmd("restore", "恢复旧版本（追加新版本，不删除历史）")
    g.add_argument("revision", type=int)
    q = cmd("qc", "检查时间轴、缺译和阅读速度（JSON）")
    q.add_argument("--duration-ms", type=int)
    q.add_argument("--lang", type=language)
    q.add_argument("--max-cps", type=float)
    q.add_argument("--glossary", type=Path)
    o = cmd("export", "导出 SRT/VTT/ASS/JSON，不覆盖已存在文件")
    o.add_argument("output", type=Path)
    o.add_argument("--lang", type=language)
    o.add_argument("--bilingual", action="store_true")
    o.add_argument("--strip-punctuation", action="store_true", help="去除原文和译文中的标点")
    o.add_argument("--style", help="ASS 字幕样式 JSON")
    o.add_argument("--allow-pending", action="store_true", help="允许可播放字幕文件省略未对齐行")
    add_parsers(sub, language)
    return p


def dumps(payload):
    return json.dumps(payload, ensure_ascii=False, indent=2)


def run(a):
    if a.command in ("probe", "jobs", "burn", "language", "test-translation", "layout", "optimize"):
        return extended_run(a)
    if a.command == "import":
        cues = parse_subtitles(a.input.read_text(encoding="utf-8-sig"), a.input.suffix)
        if not cues:
            raise ValueError("未发现字幕")
        version = project.create(a.project, cues, [], "import")
        print(dumps({"revision": version, "cues": len(cues)}))
        return 0
    if a.command == "align":
        words = json.loads(a.words.read_text(encoding="utf-8-sig"))
        if not isinstance(words, list):
            raise ValueError("词级 JSON 顶层应为数组")
        cues, pending = align_lines(a.script.read_text(encoding="utf-8-sig"), words, a.min_coverage)
        version = project.create(a.project, cues, pending, "align")
        print(dumps({"revision": version, "cues": len(cues), "pending": len(pending)}))
        return 0
    with closing(project.connect(a.project)) as db, db:
        if a.command == "media-link":
            if a.bind:
                db.execute("BEGIN IMMEDIATE")
                project.bind_media(db, a.media, a.audio_track)
            print(dumps({"matches": project.matches_media(db, a.media), "audio_track": project.audio_track(db)}))
        elif a.command == "edit":
            if all(v is None for v in (a.text, a.start_ms, a.end_ms, a.lock)):
                raise ValueError("未指定编辑内容")
            version = project.edit(db, a.id, text=a.text, lang=a.lang, start=a.start_ms, end=a.end_ms, lock=a.lock, dubbing=a.dubbing)
            print(dumps({"revision": version}))
        elif a.command == "simplify":
            from .subtitles import simplify_sources
            db.execute("BEGIN IMMEDIATE")
            version, cues, pending = project.read(db)
            count = simplify_sources(cues)
            if count:
                version = project._insert(db, cues, pending, "原文转简体")
            print(dumps({"revision": version, "updated": count}))
        elif a.command == "resolve":
            print(dumps({"revision": project.resolve_line(db, a.line, a.start_ms, a.end_ms)}))
        elif a.command == "restore":
            print(dumps({"revision": project.restore(db, a.revision)}))
        elif a.command == "history":
            rows = db.execute("SELECT id, reason, created_at FROM revisions ORDER BY id DESC").fetchall()
            print(dumps([dict(revision=r, reason=s, utc=t) for r,s,t in rows]))
        elif a.command == "detect-language":
            from .translation import detect_language
            print(dumps({"language": project.source_language(db) or detect_language(project.read(db)[1])}))
        else:
            v, cues, pending = project.read(db)
            payload = {"schema_version": project.SCHEMA, "revision": v, "media": project.media_source(db),
                       "cues": [dict(asdict(c), pending=review.pending_payload(c)) for c in cues], "pending": pending}
            if a.command == "show":
                payload["audio_track"] = project.audio_track(db)
                payload["source_language"] = project.source_language(db)
                if a.media:
                    payload["media_matches"] = project.matches_media(db, a.media)
                if a.with_plain_text:
                    for item, cue in zip(payload["cues"], cues):
                        item["plain"] = plain_text(cue)
                print(dumps(payload))
            elif a.command == "qc":
                if a.duration_ms is not None and a.duration_ms <= 0:
                    raise ValueError("--duration-ms 必须大于 0")
                if a.max_cps is not None and not 0 < a.max_cps < float("inf"):
                    raise ValueError("--max-cps 必须是正数")
                glossary = None
                if a.glossary:
                    from .language_work import load_glossary
                    if not a.lang:
                        raise ValueError("术语质检需要 --lang")
                    glossary = load_glossary(a.glossary)
                issues = check(cues, a.duration_ms, a.lang, a.max_cps, glossary)
                issues += [dict(code="unmatched_script_line", level="warning", **x) for x in pending]
                print(dumps(issues))
                return 2 if any(issue["level"] == "error" for issue in issues) else 0
            elif a.command == "export":
                kind = a.output.suffix.lower().lstrip(".")
                if kind == "json":
                    if a.lang or a.bilingual or a.style is not None:
                        raise ValueError("JSON 保留全部语言，不接受 --lang / --bilingual")
                    if a.strip_punctuation:
                        for item, cue in zip(payload["cues"], cues):
                            item.update(plain_text(cue))
                    value = dumps(payload) + "\n"
                elif kind in ("srt", "vtt", "ass"):
                    if not cues:
                        raise ValueError("没有可导出的已定时字幕")
                    if pending and not a.allow_pending:
                        raise ValueError("尚有原稿行未对齐；请先 resolve，或明确使用 --allow-pending")
                    value = render(cues, kind, a.lang, a.bilingual, style=a.style, strip_punctuation=a.strip_punctuation)
                else:
                    raise ValueError("输出扩展名必须是 .srt/.vtt/.ass/.json")
                with a.output.open("x", encoding="utf-8", newline="\n") as out:
                    out.write(value)
                print(str(a.output))
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        return run(parser().parse_args(argv))
    except (ValueError, OSError, sqlite3.Error) as e:
        print(f"错误：{e}", file=sys.stderr)
        return 1
