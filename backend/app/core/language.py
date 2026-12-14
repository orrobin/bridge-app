"""Tiny, dependency-free language detection for the two languages Bridge serves.

Bridge's audience writes in Hebrew or English. A character-class ratio is enough to pick
between those two reliably, so there's no need for a language-identification model.
"""

import re
from typing import Literal

Language = Literal["he", "en"]
SUPPORTED_LANGUAGES: tuple[Language, ...] = ("he", "en")

_HEBREW_LETTER_RE = re.compile(r"[א-ת]")
_LATIN_LETTER_RE = re.compile(r"[A-Za-z]")
# SPEAKER_n placeholders and [EMAIL]-style tokens are ours, not the user's language.
_PLACEHOLDER_RE = re.compile(r"SPEAKER_\d+|\[(?:EMAIL|PHONE|HANDLE|URL)\]")


def detect_language(text: str) -> Language:
    """Return "he" when Hebrew letters make up at least a third of the letters, else "en"."""
    cleaned = _PLACEHOLDER_RE.sub(" ", text)
    hebrew = len(_HEBREW_LETTER_RE.findall(cleaned))
    latin = len(_LATIN_LETTER_RE.findall(cleaned))
    if hebrew == 0:
        return "en"
    return "he" if hebrew * 2 >= latin else "en"


def resolve_language(requested: str | None, text: str) -> Language:
    """An explicit, supported request wins; otherwise detect from the text."""
    if requested in SUPPORTED_LANGUAGES:
        return requested  # type: ignore[return-value]
    return detect_language(text)
