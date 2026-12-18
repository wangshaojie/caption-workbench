"""Suggest transcript edits without modifying the project until the user accepts."""
from __future__ import annotations

import re
from dataclasses import replace
from difflib import SequenceMatcher

from . import project, review
from .language_work import LanguageCancelled, LanguageError, Provider, _glossary, run_language, term_pattern
from .subtitles import Cue

_HAN = r"[\u3400-\u9fff]"
_NUMBER = re.compile(r"[-+−]?\d+(?:[.,:/]\d+)*(?:[%％])?"
                     r"|[负零〇一二两三四五六七八九十百千万亿点]+(?=元|块|年|月|日|天|时|分|秒|万|亿|米|克|斤|次|倍|个)")
_NEGATION = re.compile(r"不|没|无|未|勿|禁止|(?:^|[，。！？])别|\b(?:no|never|not)\b|n't\b", re.I)
_FILLER = re.compile(r"^(?:(?:嗯+|呃+|额+)[,，、\s]+)+")
_REPEAT = re.compile(r"(然后|就是|我们|这个|那个|所以|其实|因为|如果|接下来)(?:[，,、\s]*\1)+")


def _tidy(text: str, *, clean: bool, boundary: bool) -> str:
    if not re.search(_HAN, text) or re.search(r"[\u3040-\u30ff\uac00-\ud7af]", text):
        return text
    if clean:
        text = _FILLER.sub("", text).strip() or text
        text = _REPEAT.sub(r"\1", text)
    text = re.sub(r"^(大家好|你好|您好|各位好|朋友们|同学们|首先|接下来)[ \t]+(?=" + _HAN + ")", r"\1，", text)
    text = re.sub(r"(?<=" + _HAN + r")[ \t]+(?=" + _HAN + ")", "", text)
    text = re.sub(r"(?<=" + _HAN + r")([,?!])(?=[\s\u3400-\u9fff]|$)",
                  lambda m: {",": "，", "?": "？", "!": "！"}[m[1]], text)
    text = re.sub(r"(?<=[，。！？])[ \t]+(?=" + _HAN + ")", "", text)
    text = re.sub(r"(?<=" + _HAN + r")\.$", "。", text)
    if boundary and re.search(_HAN + "$", text) and len(text) >= 3:
        if text.endswith(("吗", "呢")):
            text += "？"
        elif not text.endswith(("的", "和", "在", "把", "与", "是", "就", "因为", "所以", "然后", "但是")):
            text += "。"
    return text


def _risk(before: str, after: str, expected: str) -> str:
    if _NUMBER.findall(before) != _NUMBER.findall(after):
        return "数字有变化"
    if _NEGATION.findall(before) != _NEGATION.findall(after):
        return "请复核否定含义"
    if max(len(expected), len(after)) > 1000 or SequenceMatcher(None, expected, after).ratio() < .55:
        return "改动较大"
    return ""


def suggest(cues: list[Cue], *, provider: Provider | None = None, topic="", terms=None,
            clean=True, only=None, glossary=None, should_cancel=None,
            on_progress=None, on_resize=None, on_throttle=None, speed="balanced", on_partial=None) -> list[dict]:
    if not isinstance(topic, str) or len(topic) > 300 or type(clean) is not bool:
        raise ValueError("校正选项无效")
    if only is not None and not any(c.id == only for c in cues):
        raise ValueError("所选字幕已不存在")
    terms = _glossary(terms or {})
    if len(terms) > 60 or any(max(len(k),len(v)) > 80 for k,v in terms.items()):
        raise ValueError("最多填写 60 个术语，每个写法最长 80 字")
    mapping = {k.casefold(): v for k,v in terms.items()}
    # One left-to-right pass, longest match first. Never chain substitutions.
    pattern = re.compile("|".join(term_pattern(k) for k in sorted(terms,key=len,reverse=True)), re.I) if terms else None
    ordered = sorted(cues, key=lambda c: (c.start_ms, c.end_ms))
    indexes = {c.id:i for i,c in enumerate(ordered)}
    selected = {c.id for c in cues if not c.locked and (only is None or c.id == only)}
    prepared = []
    expected = {}
    for cue in cues:
        text = cue.source
        if cue.id in selected:
            if pattern:
                text = pattern.sub(lambda m: mapping.get(m[0].casefold(), m[0]), text)
            # Explicit spellings are expected changes. Check numbers and
            # negations against the actual source even for those replacements.
            expected[cue.id] = text
            if not provider:
                pos = indexes[cue.id]
                following = ordered[pos+1] if pos+1 < len(ordered) else None
                boundary = (following is None or following.start_ms-cue.end_ms >= 600
                            or bool(re.match(r"^(大家好|各位好|欢迎|接下来|下面我们|(?:我们|咱们)(?:今天|现在|接着))",
                                             following.source)))
                text = _tidy(text, clean=clean, boundary=boundary)
        prepared.append(replace(cue,source=text))
    revised = prepared
    if provider:
        names = list(dict.fromkeys(terms.values()))
        validated = {}

        def remember(batch):
            validated.update((c.id, c) for c in batch)

        try:
            revised = run_language(prepared, provider=provider, mode="correct", cue_ids=selected,
                                   should_cancel=should_cancel, on_progress=on_progress, on_resize=on_resize,
                                   on_throttle=on_throttle, speed=speed, on_batch=remember if on_partial else None,
                                   glossary={**{name:name for name in names}, **(glossary or {})}, clean_repeats=clean,
                                   reference={"topic":topic, "names":names})
        except LanguageCancelled:
            raise
        except LanguageError as error:
            if not on_partial or not validated or (should_cancel and should_cancel()):
                raise
            # Do not include even local replacements for unvalidated cues.
            revised = [validated.get(c.id, c) for c in cues]
            on_partial({"completed": len(validated), "total": len(selected), "reason": str(error)})
    changes = []
    for original, new in zip(cues, revised):
        if original.id in selected and original.source != new.source:
            changes.append({"id":original.id, "text":new.source,
                            "warning":_risk(original.source,new.source,expected[original.id])})
    return changes


def apply_changes(db, revision, changes):
    db.execute("BEGIN IMMEDIATE")
    current, cues, pending = project.read(db)
    if type(revision) is not int or current != revision:
        raise ValueError("工程已变更，请重新打开工程并预览校正结果")
    if not isinstance(changes, dict) or not changes.keys() <= {c.id for c in cues}:
        raise ValueError("无效的字幕选择")
    updated = 0
    for cue in cues:
        if cue.id not in changes:
            continue
        text = changes[cue.id]
        if cue.locked:
            raise ValueError("所选字幕已锁定")
        if not isinstance(text, str) or not text.strip() or len(text)>12000 or "\0" in text or "-->" in text:
            raise ValueError("校正内容无效")
        if text != cue.source:
            cue.source = text
            review.mark_source_changed(cue)
            updated += 1
    if updated:
        current = project._insert(db, cues, pending, f"文本优化 · {updated} 条")
    return {"revision":current, "updated":updated}
