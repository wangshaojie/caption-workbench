"""Reflow plain subtitle text without changing its timing."""
import re
import unicodedata


def _width(word):
    return sum(0 if unicodedata.combining(c) else (2 if unicodedata.east_asian_width(c) in ("F","W") else 1) for c in word)


def reflow(text: str, width: int) -> str:
    # Keep words intact; CJK can break between characters.
    tokens = re.findall(
        r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]|[^\s\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]+|\s+", text
    )
    lines, line, pending_space = [], "", False
    ending = "，。！？：；、）】》」』”’.,!?;:)]}"
    for token in tokens:
        if token.isspace():
            pending_space = True
            continue
        sep = " " if line and pending_space else ""
        if line and _width(line + sep + token) > width and token not in ending:
            lines.append(line)
            line = token
        else:
            line += sep + token
        pending_space = False
    if line:
        lines.append(line)
    return "\n".join(lines)
