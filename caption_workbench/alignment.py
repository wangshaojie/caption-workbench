from __future__ import annotations

from bisect import bisect_right
from difflib import SequenceMatcher
import unicodedata

from .subtitles import Cue


def _norm(s: str) -> str:
    return "".join(x for x in unicodedata.normalize("NFKC", s).casefold() if x.isalnum())


def _links(target: str, source: str) -> dict[int, int]:
    if source == target:
        return dict(zip(range(len(target)), range(len(source))))
    window = 5000
    links: dict[int, int] = {}

    def window_match(a0, a1, b0, b1):
        if max(a1 - a0, b1 - b0) > window:
            return
        blocks = SequenceMatcher(None, target[a0:a1], source[b0:b1], autojunk=False).get_matching_blocks()
        for a, b, size in blocks:
            links.update((a0 + a + k, b0 + b + k) for k in range(size))

    if max(len(target), len(source)) <= window:
        window_match(0, len(target), 0, len(source))
        return links

    # Unique anchors bound quadratic matching windows for long projects.
    length = 20
    seeds = {target[i:i+length] for i in range(0, len(target)-length+1, 150)}
    positions = {}
    for i in range(len(source)-length+1):
        key = source[i:i+length]
        if key in seeds:
            positions[key] = -1 if key in positions else i
    t = s = 0
    for i in range(0, len(target)-length+1, 150):
        key = target[i:i+length]
        j = positions.get(key, -1)
        if j < s or target.find(key, i+1) != -1:
            continue
        window_match(t, i, s, j)
        links.update((i + k, j + k) for k in range(length))
        t, s = i + length, j + length
    window_match(t, len(target), s, len(source))
    return links


def align_lines(script: str, words: list[dict], min_coverage: float = 0.8):
    """Monotonic matching to provided word timestamps, not acoustic forced alignment."""
    if not 0 < min_coverage <= 1:
        raise ValueError("--min-coverage 需在 (0, 1] 范围内")
    timed = []
    previous_start = -1
    for i, w in enumerate(words, 1):
        if not isinstance(w, dict) or not isinstance(w.get("text"), str):
            raise ValueError(f"第 {i} 个词缺少 text")
        a, b = w.get("start_ms"), w.get("end_ms")
        if type(a) is not int or type(b) is not int or a < 0 or a < previous_start or b <= a:
            raise ValueError(f"第 {i} 个词时间不合法或未按开始时间排序")
        previous_start = a
        clean = _norm(w["text"])
        if clean:
            timed.append((clean, a, b))
    lines = [(i, s.strip(), _norm(s)) for i, s in enumerate(script.splitlines(), 1) if s.strip()]
    if not timed or not lines or not any(n for _, _, n in lines):
        raise ValueError("需要非空原稿与带时间戳的词")
    source = "".join(c for c, _, _ in timed)
    target = "".join(c for _, _, c in lines)
    if max(len(source), len(target)) > 150000:
        raise ValueError("单次对齐最多 150000 个归一化字符，请按小节分开")
    starts, pos = [], 0
    for n, _, _ in timed:
        starts.append(pos)
        pos += len(n)
    linked = _links(target, source)
    offset, last_end, cues, pending = 0, -1, [], []
    for line_no, original, normalized in lines:
        length = len(normalized)
        indices = [linked[i] for i in range(offset, offset+length) if i in linked]
        offset += length
        coverage = len(indices) / length if length else 0
        if coverage >= min_coverage and indices:
            _, a, _ = timed[bisect_right(starts, indices[0])-1]
            _, _, b = timed[bisect_right(starts, indices[-1])-1]
            if a >= last_end and b > a:
                note = "部分字词未匹配，请试听确认" if coverage < 1 else ""
                cues.append(Cue(a, b, original, review=note))
                last_end = b
                continue
        pending.append({"line": line_no, "text": original, "coverage": round(coverage, 3), "reason": "匹配覆盖不足或词边界与上一句冲突"})
    return cues, pending
