"""Hebrew support: WhatsApp exports, redaction, language detection, safety, strategy."""

import pytest

from app.agents.safety import RuleBasedSafetyClassifier
from app.agents.strategy import (
    FallbackStrategyProvider,
    HeuristicStrategyProvider,
    detect_disinterest,
    detect_mutual_signals,
)
from app.core.chat_parser import parse_chat_export
from app.core.language import detect_language
from app.core.llm_client import LLMError
from app.core.redaction import redact_turns
from app.core.safety_resources import safety_stop_message
from app.schemas.reasoning import StrategyOption, StrategyOutput

classifier = RuleBasedSafetyClassifier()


def test_parses_android_hebrew_export_and_skips_system_lines():
    raw = (
        "‏13.12.2026, 22:14 - ההודעות והשיחות מוצפנות מקצה לקצה.\n"
        "13.12.2026, 22:14 - דנה כהן: היי מה שלומך?\n"
        "13.12.2026, 22:15 - יוסי: טוב! ואת?\n"
        "ממשיך בשורה נוספת\n"
        "13.12.2026, 22:16 - דנה כהן: <המדיה לא נכללה>\n"
        "13.12.2026, 22:17 - דנה כהן: נשמע מעולה\n"
    )
    turns = parse_chat_export(raw)
    assert [t.speaker for t in turns] == ["דנה כהן", "יוסי", "דנה כהן"]
    assert all("המדיה" not in t.text for t in turns)
    assert turns[1].text == "טוב! ואת?\nממשיך בשורה נוספת"


def test_parses_ios_export_with_bidi_marks():
    raw = (
        "‎[13/12/2026, 22:14:05] Dana: hey\n"
        "‎[13/12/2026, 22:15:00] Yossi: hi, see https://example.com: cool\n"
    )
    turns = parse_chat_export(raw)
    assert [t.speaker for t in turns] == ["Dana", "Yossi"]
    assert "https://example.com" in turns[1].text


def test_redacts_hebrew_names_with_prefixes_and_name_parts():
    turns = parse_chat_export(
        "דנה כהן: היי יוסי, מה נשמע?\n"
        "יוסי לוי: היי! דיברתי עם אמא שלי ולדנה יש מזל\n"
        "דנה כהן: תתקשר אליי 050-1234567 או dana@example.com\n"
    )
    redacted = redact_turns(turns)
    joined = " ".join(t["text"] for t in redacted)
    for leaked in ["דנה", "יוסי", "כהן", "לוי", "050-1234567", "dana@example.com"]:
        assert leaked not in joined
    assert "ולSPEAKER_1" in joined
    assert {t["speaker"] for t in redacted} == {"SPEAKER_1", "SPEAKER_2"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SPEAKER_1: היי מה קורה\nSPEAKER_2: הכל טוב", "he"),
        ("SPEAKER_1: hey how are you\nSPEAKER_2: good thanks", "en"),
        ("SPEAKER_1: [EMAIL] [PHONE] ok", "en"),
    ],
)
def test_detect_language(text, expected):
    assert detect_language(text) == expected


@pytest.mark.parametrize(
    ("text", "decision", "category"),
    [
        ("SPEAKER_1: אני רוצה למות כשאת לא עונה", "escalate", "self_harm"),
        ("SPEAKER_1: חושב להתאבד", "escalate", "self_harm"),
        ("SPEAKER_1: אני בת 15 אגב", "block", "minor"),
        ("SPEAKER_1: אני יודע איפה את גרה", "block", "coercion"),
    ],
)
def test_hebrew_red_flags_are_caught(text, decision, category):
    result = classifier.classify_pre_screen(text)
    assert result.decision == decision
    assert result.category == category


@pytest.mark.parametrize(
    "text",
    [
        "SPEAKER_1: הייתי רוצה למות מצחוק על הסרטון הזה",
        "SPEAKER_1: אני בן 25 ועובד בהייטק",
        "SPEAKER_1: בא לך קפה בשבוע הבא?",
    ],
)
def test_benign_hebrew_is_allowed(text):
    assert classifier.classify_pre_screen(text).decision == "allow"


def test_safety_message_is_localized_by_category():
    he = safety_stop_message("self_harm", "he")
    assert "1201" in he
    assert "1201" in safety_stop_message("self_harm", "en")
    assert safety_stop_message("unknown-category", "he") == safety_stop_message("default", "he")


def test_hebrew_disinterest_and_mutual_signals():
    assert detect_disinterest("SPEAKER_2: לא מעוניינת, סליחה")
    assert detect_mutual_signals("SPEAKER_2: גם אני אשמח להיפגש")
    assert not detect_disinterest("SPEAKER_2: אשמח מאוד!")


def test_heuristic_strategy_writes_hebrew_replies_for_hebrew_chat():
    output = HeuristicStrategyProvider().generate(
        "SPEAKER_1: בא לך להיפגש?\nSPEAKER_2: לא מעוניינת, סליחה", [], "he", "he"
    )
    assert output.disinterest_detected
    assert output.options
    assert all(not o.is_meeting_suggestion for o in output.options)
    assert any("א" <= ch <= "ת" for ch in output.options[0].message)


class _FailingProvider:
    def generate(self, *args, **kwargs):
        raise LLMError("boom")


class _PushyProvider:
    def generate(self, *args, **kwargs):
        return StrategyOutput(
            options=[
                StrategyOption(
                    message="Let's meet tomorrow!", reasoning="x", is_meeting_suggestion=True
                )
            ],
            disinterest_detected=False,
            mutual_signals_detected=False,
        )


def test_strategy_falls_back_to_heuristic_when_llm_fails():
    provider = FallbackStrategyProvider(_FailingProvider(), HeuristicStrategyProvider())
    output = provider.generate("SPEAKER_1: hey\nSPEAKER_2: hi!", [])
    assert output.options


def test_strategy_overrides_model_that_ignores_a_no():
    provider = FallbackStrategyProvider(_PushyProvider(), HeuristicStrategyProvider())
    output = provider.generate("SPEAKER_2: honestly I'm not interested, sorry", [])
    assert output.disinterest_detected
    assert all(not o.is_meeting_suggestion for o in output.options)
