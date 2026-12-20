from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from uuid import uuid4

_TIMING = re.compile(r"(?P<a>(?:\d{2,}:)?[0-5]\d:[0-5]\d[.,]\d{3})\s+-->\s+(?P<b>(?:\d{2,}:)?[0-5]\d:[0-5]\d[.,]\d{3})(?:[ \t].*)?$")


def new_id() -> str:
    return uuid4().hex[:12]


@dataclass
class Cue:
    start_ms: int
    end_ms: int
    source: str
    id: str = field(default_factory=new_id)
    translations: dict[str, str] = field(default_factory=dict)
    locked: bool = False
    review: str = ""
    dubbing: dict[str, str] = field(default_factory=dict)


def without_punctuation(text: str) -> str:
    """Clean subtitle content only, keeping word boundaries and nonempty lines."""
    lines = []
    for line in text.splitlines():
        chars = []
        for i, char in enumerate(line):
            if char in "'’ʼ＇" and 0 < i < len(line)-1 and line[i-1].isalpha() and line[i+1].isalpha():
                continue
            if unicodedata.category(char).startswith("P") or char in "~～":
                char = " "
            chars.append(char)
        clean = " ".join("".join(chars).split())
        if clean:
            lines.append(clean)
    return "\n".join(lines)


def plain_text(cue: Cue) -> dict:
    return {"source": without_punctuation(cue.source),
            "translations": {lang: without_punctuation(text) for lang, text in cue.translations.items()}}


def is_chinese(language: str | None) -> bool:
    return (language or "").lower().replace("_", "-").split("-")[0] in {"zh", "cmn", "yue", "chinese"}


@lru_cache(maxsize=1)
def _simplifier():
    try:
        from opencc import OpenCC
    except ImportError as exc:
        raise ValueError("中文简化组件未安装，请安装项目依赖 opencc") from exc
    return OpenCC("t2s")


def simplify_sources(cues: list[Cue]) -> int:
    converter = _simplifier()
    changed = 0
    for cue in cues:
        if cue.locked:
            continue
        text = converter.convert(cue.source)
        if text != cue.source:
            cue.source = text
            changed += 1
    return changed


def to_ms(s: str) -> int:
    *hour, minute, seconds = s.replace(",", ".").split(":")
    sec, ms = seconds.split(".")
    return ((int(hour[0]) * 60 if hour else 0) + int(minute)) * 60000 + int(sec) * 1000 + int(ms)


def timestamp(ms: int, sep: str = ",") -> str:
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, rem = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{rem:03}"


def parse_subtitles(text: str, kind: str) -> list[Cue]:
    kind = kind.lower().lstrip(".")
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    blocks = re.split(r"\n[ \t]*\n+", text) if text else []
    if kind == "vtt":
        if not blocks or not re.fullmatch(r"WEBVTT(?:[ \t].*)?", blocks[0].splitlines()[0]):
            raise ValueError("WebVTT 文件缺少 WEBVTT 标头")
        blocks = blocks[1:]
    elif kind != "srt":
        raise ValueError("仅支持 SRT 或 VTT 导入")
    cues = []
    for i, block in enumerate(blocks, 1):
        lines = block.splitlines()
        if kind == "vtt" and re.match(r"^(?:NOTE(?:[ \t]|$)|STYLE$|REGION$)", lines[0]):
            continue
        pos = next((p for p in range(min(2, len(lines))) if _TIMING.fullmatch(lines[p].strip())), None)
        if pos is None:
            raise ValueError(f"第 {i} 个字幕块没有合法时间行")
        match = _TIMING.fullmatch(lines[pos].strip())
        cues.append(Cue(to_ms(match["a"]), to_ms(match["b"]), "\n".join(lines[pos+1:])))
    return cues


def check(cues: list[Cue], duration_ms: int | None = None,
          language: str | None = None, max_cps: float | None = None,
          glossary: dict[str, str] | None = None) -> list[dict]:
    issues = []
    def add(c: Cue, code: str, level: str, detail: str):
        issues.append(dict(cue_id=c.id, time_ms=c.start_ms, code=code, level=level, detail=detail))
    latest_end = -1
    for c in sorted(cues, key=lambda k: (k.start_ms, k.end_ms, k.id)):
        if c.start_ms < 0 or c.end_ms <= c.start_ms:
            add(c, "range", "error", "时间轴必须满足 0 ≤ 开始 < 结束")
        else:
            if c.start_ms < latest_end:
                add(c, "overlap", "warning", "与同轨另一条字幕重叠")
            latest_end = max(latest_end, c.end_ms)
        if duration_ms is not None and c.end_ms > duration_ms:
            add(c, "bounds", "error", "超过媒体时长")
        if not c.source.strip():
            add(c, "empty", "error", "原文为空")
        if c.review:
            add(c, "alignment_review", "warning", c.review)
        value = c.translations.get(language, "") if language else c.source
        if language and not value.strip():
            add(c, "missing_translation", "warning", f"缺少 {language} 译文")
        if glossary and language and value.strip():
            for source, term in glossary.items():
                if source.casefold() in c.source.casefold() and term.casefold() not in value.casefold():
                    add(c, "glossary", "warning", f"术语 {source} 应译为 {term}")
        if value and max_cps and c.end_ms > c.start_ms:
            cps = sum(not ch.isspace() for ch in value) * 1000 / (c.end_ms - c.start_ms)
            if cps > max_cps:
                add(c, "speed", "warning", f"{cps:.1f} 字符/秒，超过 {max_cps:g}")
    return issues


def _ass_time(ms: int) -> str:
    hours, rest = divmod(ms, 3600000)
    minutes, rest = divmod(rest, 60000)
    seconds, rest = divmod(rest, 1000)
    return f"{hours}:{minutes:02}:{seconds:02}.{rest // 10:02}"


def _ass_options(data: dict) -> dict:
    defaults = dict(font="Arial", size=48, color="#ffffff", stroke="#000000",
                    outline=2, position="bottom", margin=6, box=False, bold=False)
    if not isinstance(data, dict) or data.keys() - defaults.keys():
        raise ValueError("字幕样式参数不正确")
    s = {**defaults, **data}
    if s["font"] not in ("Arial", "Microsoft YaHei", "SimHei", "SimSun", "KaiTi", "Noto Sans CJK SC"):
        raise ValueError("不支持的字幕字体")
    for key, low, high in [("size", 20, 100), ("outline", 0, 10), ("margin", 0, 35)]:
        if type(s[key]) is not int or not low <= s[key] <= high:
            raise ValueError(f"字幕样式 {key} 需要 {low} 到 {high} 的整数")
    if type(s["box"]) is not bool or type(s["bold"]) is not bool or s["position"] not in ("top", "center", "bottom"):
        raise ValueError("字幕样式参数不正确")
    return s


def _ass_styles(style: str | None, bilingual: bool) -> dict[str, dict]:
    data = json.loads(style) if style is not None else {}
    if not (bilingual and isinstance(data, dict) and {"source", "target"} <= data.keys() <= {"source", "target", "order"}):
        return {"Default": _ass_options(data)}

    source, target = _ass_options(data["source"]), _ass_options(data["target"])
    order = data.get("order", "target-top")
    if order not in ("target-top", "source-top"):
        raise ValueError("字幕样式参数不正确")
    upper_name, upper = ("Translation", target) if order == "target-top" else ("Default", source)
    lower_name, lower = ("Default", source) if order == "target-top" else ("Translation", target)
    # libass stacks events on the same layer away from the edge, in file order.
    # The upper line reserves room for the lower line, even when either wraps.
    if source["position"] == target["position"]:
        if source["position"] == "bottom":
            upper["margin"] = max(upper["margin"], lower["margin"])
            return {lower_name: lower, upper_name: upper}
        if source["position"] == "top":
            lower["margin"] = max(lower["margin"], upper["margin"])
            return {upper_name: upper, lower_name: lower}
        # Anchor the two blocks on opposite sides of the vertical midpoint.
        upper.update(position="bottom", margin=50)
        lower.update(position="top", margin=50)
        return {upper_name: upper, lower_name: lower}
    return {"Translation": target, "Default": source}


def _ass_style(name: str, s: dict, width: int) -> str:
    def bgr(value):
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("字幕颜色需要 #RRGGBB 格式")
        return "&H00" + (value[5:7] + value[3:5] + value[1:3]).upper()

    align = {"top": 8, "center": 5, "bottom": 2}[s["position"]]
    side = round(width / 30)
    margin = round(1080 * s["margin"] / 100)
    return (f"Style: {name},{s['font']},{s['size']},{bgr(s['color'])},&H000000FF,"
            f"{bgr(s['stroke'])},&H80000000,{-int(s['bold'])},0,0,0,100,100,0,0,"
            f"{3 if s['box'] else 1},{s['outline']},0,{align},{side},{side},{margin},1")


def render(cues: list[Cue], kind: str, lang: str | None, bilingual: bool,
           *, style: str | None = None, play_width: int = 1920, strip_punctuation: bool = False) -> str:
    if style is not None and kind != "ass":
        raise ValueError("自定义样式仅适用于 ASS 字幕和压制视频")
    if bilingual and not lang:
        raise ValueError("双语导出需要 --lang")
    if any(x["level"] == "error" for x in check(cues)):
        raise ValueError("字幕有硬错误，请先运行 qc")
    out = ["WEBVTT\n"] if kind == "vtt" else []
    if kind == "ass":
        styles = _ass_styles(style, bilingual)
        scaling = "\nScaledBorderAndShadow: yes" if style else ""
        out = [f"[Script Info]\nScriptType: v4.00+\nPlayResX: {play_width}\nPlayResY: 1080\nWrapStyle: 0{scaling}",
               "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
               *(_ass_style(name, options, play_width) for name, options in styles.items()),
               "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    count = 0
    for c in sorted(cues, key=lambda k: (k.start_ms, k.end_ms)):
        source = without_punctuation(c.source) if strip_punctuation else c.source
        target = c.translations.get(lang, "") if lang else ""
        if lang and not target.strip() and source:
            raise ValueError(f"{c.id} 缺少 {lang} 译文")
        if strip_punctuation:
            target = without_punctuation(target)
        value = "\n".join([target, source]) if bilingual else (target if lang else source)
        if not value.strip():
            continue
        count += 1
        if kind == "ass":
            begin = _ass_time(c.start_ms)
            finish = _ass_time(c.end_ms + 9)
            texts = {"Default": source, "Translation": target} if len(styles) == 2 else {"Default": value}
            for name in styles:
                if not texts[name]:
                    continue
                # Prevent either subtitle from becoming ASS tags or control sequences.
                text = "\n".join(line for line in texts[name].splitlines() if line.strip())
                text = text.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"})).replace("\n", r"\N")
                out.append(f"Dialogue: 0,{begin},{finish},{name},,0,0,0,,{text}")
        else:
            value = "\n".join(line for line in value.splitlines() if line.strip())
            sep = "." if kind == "vtt" else ","
            index = "" if kind == "vtt" else f"{count}\n"
            out.append(f"{index}{timestamp(c.start_ms, sep)} --> {timestamp(c.end_ms, sep)}\n{value}\n")
    if strip_punctuation and not count:
        raise ValueError("去除标点后没有可导出的字幕，请关闭「去除标点」或补充字幕文字")
    return "\n".join(out) + "\n"
