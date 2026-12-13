import re

from app.core.chat_parser import ParsedTurn

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_HANDLE_RE = re.compile(r"(?<!\w)@\w+")
# Loose match for phone-number-shaped runs of digits/separators (7+ digits).
_PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\-.\s()]{5,}\d)(?!\w)")

_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (_EMAIL_RE, "[EMAIL]"),
    (_URL_RE, "[URL]"),
    (_HANDLE_RE, "[HANDLE]"),
    (_PHONE_RE, "[PHONE]"),
]

# Hebrew attaches one or two prefix letters to a name ("לדנה", "שדנה", "ולדנה"),
# so a name match may be preceded by them and still count as the name.
_HEBREW_PREFIXES = "ובלמשהכ"
_MIN_NAME_PART_LENGTH = 2


def _redact_pii(text: str) -> str:
    for pattern, placeholder in _PII_PATTERNS:
        text = pattern.sub(placeholder, text)
    return text


def _name_pattern(name: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?<!\w)([{_HEBREW_PREFIXES}]{{0,2}}){re.escape(name)}(?!\w)", re.IGNORECASE
    )


def _name_variants(speaker: str) -> list[str]:
    """The full label plus each part of it ("Dana Cohen" -> "Dana Cohen", "Dana", "Cohen"),
    longest first so the full name is replaced before its parts."""
    parts = [part for part in re.split(r"\s+", speaker.strip()) if part]
    variants = {speaker.strip(), *[p for p in parts if len(p) >= _MIN_NAME_PART_LENGTH]}
    return sorted((v for v in variants if v), key=len, reverse=True)


def redact_turns(turns: list[ParsedTurn]) -> list[dict[str, str]]:
    """Redact PII and speaker names before anything is persisted or sent to an LLM.

    Speaker labels are replaced with generic SPEAKER_n tokens (in order of first
    appearance), and any mentions of those names (or of each part of a multi-word
    name) within message text are also replaced, since real names must never reach
    storage or a model call.
    """
    speaker_placeholders: dict[str, str] = {}
    for turn in turns:
        if turn.speaker not in speaker_placeholders:
            speaker_placeholders[turn.speaker] = f"SPEAKER_{len(speaker_placeholders) + 1}"

    name_patterns: list[tuple[re.Pattern[str], str]] = []
    for speaker, placeholder in speaker_placeholders.items():
        for variant in _name_variants(speaker):
            name_patterns.append((_name_pattern(variant), placeholder))
    # Longest names first across all speakers, so "Dana Cohen" wins over "Dana".
    name_patterns.sort(key=lambda item: len(item[0].pattern), reverse=True)

    redacted: list[dict[str, str]] = []
    for turn in turns:
        text = _redact_pii(turn.text)
        for pattern, placeholder in name_patterns:
            text = pattern.sub(rf"\g<1>{placeholder}", text)
        redacted.append({"speaker": speaker_placeholders[turn.speaker], "text": text})

    return redacted
