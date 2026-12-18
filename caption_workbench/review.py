"""Track subtitle translations that still need a manual re-check.

A cue keeps one review string. It is a list of parts joined by "；". Each part
is either a free-text note (short display time, unmatched words) that the
language pipeline must never touch, or a stale marker with the affected target
languages in full-width brackets:

    原文已修改，请复核现有译文（en、ja）；字幕停留少于 350 ms，请试听

Two kinds of marker exist:

* translation stale — the source text changed, so the existing translation no
  longer matches it;
* dubbing stale — the translation changed, so the spoken script no longer
  matches it.

Markers written by older builds carry no language list. They are read as
"every language of this cue", so an existing project keeps its meaning.
"""
from __future__ import annotations

import re
from typing import Iterable, NamedTuple

TRANSLATION_MESSAGE = "原文已修改，请复核现有译文"
DUBBING_MESSAGE = "译文已修改，请复核现有配音稿"

# Wording used by earlier builds and what each wording implied.
_LEGACY = {
    TRANSLATION_MESSAGE: ("translation",),
    "原文已修改，请复核现有译文和配音稿": ("translation", "dubbing"),
    "原文已修改，请复核翻译与配音文案": ("translation", "dubbing"),
    "原文已优化，请复核现有译文和配音稿": ("translation", "dubbing"),
    DUBBING_MESSAGE: ("dubbing",),
}
_PART = re.compile(r"^(?P<text>[^（；]+?)(?:（(?P<langs>[^）]*)）)?$")


class State(NamedTuple):
    """Everything a cue review string currently says."""
    notes: tuple[str, ...]
    translation: frozenset[str]
    dubbing: frozenset[str]


class Pending(NamedTuple):
    """Languages of one cue that still need a new pass."""
    id: str
    translations: tuple[str, ...]
    dubbing: tuple[str, ...]

    @property
    def any(self) -> bool:
        return bool(self.translations or self.dubbing)


def parse(cue) -> State:
    """Read the review string of a cue."""
    notes: list[str] = []
    translation: set[str] = set()
    dubbing: set[str] = set()
    for chunk in (cue.review or "").split("；"):
        chunk = chunk.strip()
        if not chunk:
            continue
        match = _PART.match(chunk)
        text = match.group("text") if match else chunk
        scope = match.group("langs") if match else None
        kinds = _LEGACY.get(text)
        if kinds is None:
            notes.append(chunk)
            continue
        # A marker without a language list applies to every language of the cue.
        languages = set(scope.split("、")) if scope else None
        if "translation" in kinds:
            translation |= set(languages) if languages is not None else set(cue.translations)
        if "dubbing" in kinds:
            dubbing |= set(languages) if languages is not None else set(cue.dubbing)
    return State(tuple(notes), frozenset(translation), frozenset(dubbing))


def render(notes: Iterable[str], translation: Iterable[str], dubbing: Iterable[str]) -> str:
    """Write the review string of a cue."""
    parts = list(notes)
    translation = sorted(set(translation))
    dubbing = sorted(set(dubbing))
    if translation:
        parts.append(TRANSLATION_MESSAGE + "（" + "、".join(translation) + "）")
    if dubbing:
        parts.append(DUBBING_MESSAGE + "（" + "、".join(dubbing) + "）")
    return "；".join(parts)


def _apply(cue, translation: set[str], dubbing: set[str]) -> bool:
    """Store the marker state and report whether the review string changed."""
    value = render(parse(cue).notes, translation, dubbing)
    if value == (cue.review or ""):
        return False
    cue.review = value
    return True


def mark_source_changed(cue) -> bool:
    """The source text changed, so every existing translation is out of date."""
    state = parse(cue)
    translation = set(state.translation) | set(cue.translations)
    dubbing = set(state.dubbing) | set(cue.dubbing)
    return _apply(cue, translation, dubbing)


def mark_translation_stale(cue, scope: Iterable[str]) -> bool:
    """The listed translations no longer match the source text."""
    state = parse(cue)
    translation = set(state.translation) | set(scope)
    return _apply(cue, translation, set(state.dubbing))


def mark_dubbing_stale(cue, scope: Iterable[str]) -> bool:
    """The listed spoken scripts no longer match the translation."""
    state = parse(cue)
    dubbing = set(state.dubbing) | set(scope)
    return _apply(cue, set(state.translation), dubbing)


def resolve_translation(cue, language: str, *, changed: bool = False) -> bool:
    """A fresh translation for one language drops its stale translation mark."""
    state = parse(cue)
    translation = set(state.translation) - {language}
    dubbing = set(state.dubbing)
    if changed and language in cue.dubbing:
        dubbing.add(language)
    return _apply(cue, translation, dubbing)


def resolve_dubbing(cue, language: str) -> bool:
    """A fresh spoken script drops its stale dubbing mark."""
    state = parse(cue)
    return _apply(cue, set(state.translation), set(state.dubbing) - {language})


def pending(cue) -> Pending:
    """Languages of one cue that still need a new pass."""
    state = parse(cue)
    return Pending(cue.id, tuple(sorted(state.translation)), tuple(sorted(state.dubbing)))


def pending_cues(cues: Iterable) -> list[Pending]:
    """Every cue that still needs a new translation or a new spoken script."""
    result = [pending(cue) for cue in cues]
    return [item for item in result if item.any]


def pending_payload(cue) -> dict:
    """The review state of one cue, ready for the project payload."""
    state = parse(cue)
    return {"translation": sorted(state.translation), "dubbing": sorted(state.dubbing)}
