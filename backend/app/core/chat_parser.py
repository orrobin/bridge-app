import re
from dataclasses import dataclass

# Analysis looks at the most recent turns only; older history adds cost, not signal.
MAX_TURNS_ANALYZED = 150

# Invisible bidi/format characters WhatsApp sprinkles into exports (especially Hebrew ones):
# LRM/RLM, LRE..RLO, LRI..PDI, BOM, zero-width space/joiners.
_BIDI_MARKS_RE = re.compile("[​-‏‪-‮⁦-⁩﻿]")

_DATE = r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}"
_TIME = r"\d{1,2}:\d{2}(?::\d{2})?(?:\s?[APap]\.?\s?[Mm]\.?)?"

# Android export: "6/25/26, 10:14 PM - Alex: hey" / Hebrew locale "13.12.2026, 22:14 - דנה: היי"
_ANDROID_PREFIX_RE = re.compile(rf"^{_DATE},?\s+{_TIME}\s*[-–]\s*")
# iOS export: "[13/12/2026, 22:14:05] Dana: hey"
_IOS_PREFIX_RE = re.compile(rf"^\[{_DATE},?\s+{_TIME}\]\s*")

# "Speaker: message" once any timestamp prefix has been removed.
_SPEAKER_LINE_RE = re.compile(r"^([^:\n]{1,80}):(\s*)(.*)$")

# Lines WhatsApp writes on its own behalf; they carry no conversational signal.
_SYSTEM_MESSAGES = frozenset(
    {
        "<media omitted>",
        "<המדיה הושמטה>",
        "<המדיה לא נכללה>",
        "<מדיה לא נכללה>",
        "this message was deleted",
        "you deleted this message",
        "הודעה זו נמחקה",
        "מחקת הודעה זו",
        "image omitted",
        "video omitted",
        "audio omitted",
        "sticker omitted",
        "gif omitted",
        "document omitted",
        "התמונה הושמטה",
        "הסרטון הושמט",
        "השמע הושמט",
        "המדבקה הושמטה",
        "null",
    }
)


class ChatParseError(ValueError):
    """Raised when the uploaded text can't be parsed into speaker turns."""


@dataclass(frozen=True)
class ParsedTurn:
    speaker: str
    text: str


def _strip_timestamp(line: str) -> tuple[str, bool]:
    """Remove a WhatsApp timestamp prefix; report whether one was present."""
    for prefix_re in (_IOS_PREFIX_RE, _ANDROID_PREFIX_RE):
        match = prefix_re.match(line)
        if match:
            return line[match.end() :], True
    return line, False


def _is_system_message(text: str) -> bool:
    return text.strip().lower() in _SYSTEM_MESSAGES


def _looks_like_speaker(label: str) -> bool:
    # A real name has at least one letter; this rejects "22" from a stray "22:14".
    return any(ch.isalpha() for ch in label)


def parse_chat_export(raw_text: str) -> list[ParsedTurn]:
    """Split a pasted chat or a WhatsApp export (Android or iOS, Hebrew or English locale)
    into speaker turns. System lines (encryption notices, "media omitted", deleted
    messages) are skipped; unlabeled lines continue the previous message."""
    if not raw_text or not raw_text.strip():
        raise ChatParseError("Uploaded chat is empty")

    turns: list[ParsedTurn] = []

    for raw_line in raw_text.splitlines():
        line = _BIDI_MARKS_RE.sub("", raw_line).strip()
        if not line:
            continue

        body, had_timestamp = _strip_timestamp(line)
        match = _SPEAKER_LINE_RE.match(body)
        # Without a timestamp, require "Name: text" with a space, so a URL ("https://...")
        # or a time ("at 22:30") inside a message isn't mistaken for a new speaker.
        is_speaker_line = (
            match is not None
            and _looks_like_speaker(match.group(1))
            and (had_timestamp or (match.group(2) != "" and match.group(3) != ""))
        )
        if is_speaker_line:
            speaker, text = match.group(1).strip(), match.group(3).strip()
            if not text or _is_system_message(text):
                continue
            turns.append(ParsedTurn(speaker=speaker, text=text))
        elif had_timestamp:
            # Timestamped line with no "Name:" -- a WhatsApp system notice
            # ("Messages and calls are end-to-end encrypted", "X joined", ...).
            continue
        elif turns:
            # continuation of a multi-line message
            previous = turns[-1]
            turns[-1] = ParsedTurn(speaker=previous.speaker, text=f"{previous.text}\n{line}")
        else:
            raise ChatParseError(
                f"Could not find a speaker label (e.g. 'Name: message') on line: {line[:80]!r}"
            )

    if not turns:
        raise ChatParseError("No message turns could be parsed from the uploaded chat")

    distinct_speakers = {turn.speaker for turn in turns}
    if len(distinct_speakers) < 2:
        raise ChatParseError(
            "Expected at least two distinct speakers in the conversation, found "
            f"{len(distinct_speakers)}"
        )

    return turns
