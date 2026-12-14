import logging
import re
from typing import Protocol

from pydantic import ValidationError

from app.agents.analyst import LANGUAGE_NAMES
from app.core.config import Settings, get_settings
from app.core.language import Language
from app.core.llm_client import LLMClient, LLMError
from app.schemas.reasoning import EmotionalRead, EmotionalReadList

logger = logging.getLogger(__name__)

_POSITIVE_WORDS = re.compile(
    r"\b(haha|lol|excited|love|great|awesome|fun|glad|happy|looking forward)\b"
    r"|חחח|כיף|מתרגש|מתרגשת|אוהב|אוהבת|מדהים|מושלם|שמח|שמחה|מחכה|וואו|איזה יופי|😂|😍|🥰|😊",
    re.IGNORECASE,
)
_SHORT_REPLY_PATTERN = re.compile(
    r"^(ok|okay|sure|k|fine|אוקיי|אוקי|אוק|בסדר|סבבה|טוב|כן|אה|👍)\.?$", re.IGNORECASE
)

_TEXT = {
    "en": {
        "warm": (
            "Some messages use warm, enthusiastic language, which could suggest "
            "genuine interest or comfort in the conversation."
        ),
        "warm_counter": (
            "Could also just be someone's normal texting style regardless of "
            "how they feel about this specific conversation."
        ),
        "short": (
            "There are some very short, low-effort-looking replies in this thread, "
            "which could suggest reduced engagement."
        ),
        "short_counter": (
            "Could also just mean they were busy, on their phone briefly, or are "
            "naturally a low-word-count texter -- short replies alone aren't reliable "
            "evidence of disinterest."
        ),
        "neutral": "No strong emotional signal stands out either way in this excerpt.",
        "neutral_counter": (
            "A short or neutral-sounding excerpt can still sit inside a warm "
            "overall conversation -- this read is about this excerpt alone, not "
            "the whole thread."
        ),
    },
    "he": {
        "warm": (
            "בחלק מההודעות יש שפה חמה ונלהבת, וזה יכול להעיד על עניין אמיתי או על נוחות בשיחה."
        ),
        "warm_counter": (
            "ייתכן שזה פשוט סגנון הכתיבה הרגיל של האדם, בלי קשר למה שהוא מרגיש לגבי השיחה הזאת."
        ),
        "short": ("יש בשיחה כמה תשובות קצרות מאוד, וזה יכול להעיד על מעורבות נמוכה יותר."),
        "short_counter": (
            "ייתכן גם שהצד השני היה עסוק, הציץ בטלפון לרגע, או פשוט כותב קצר מטבעו. "
            "תשובות קצרות לבדן הן לא ראיה אמינה לחוסר עניין."
        ),
        "neutral": "אין בקטע הזה אות רגשי חזק לכאן או לכאן.",
        "neutral_counter": (
            "גם קטע קצר או ניטרלי יכול להיות חלק משיחה חמה. הקריאה הזאת נוגעת רק לקטע הזה, "
            "לא לכל הקשר."
        ),
    },
}


class EQProvider(Protocol):
    def analyze(self, conversation_text: str, language: Language = "en") -> list[EmotionalRead]: ...


class HeuristicEQProvider:
    """Deterministic provider used when Claude isn't configured, and as the fallback.

    Every read is paired with a required counter_read, enforced by the
    EmotionalRead schema (not optional), regardless of which provider is active.
    """

    def analyze(self, conversation_text: str, language: Language = "en") -> list[EmotionalRead]:
        text = _TEXT.get(language, _TEXT["en"])
        reads: list[EmotionalRead] = []
        lines = [line for line in conversation_text.splitlines() if line.strip()]

        if any(_POSITIVE_WORDS.search(line) for line in lines):
            reads.append(
                EmotionalRead(
                    read=text["warm"], confidence="low", counter_read=text["warm_counter"]
                )
            )

        if any(_SHORT_REPLY_PATTERN.search(line.split(":")[-1].strip()) for line in lines):
            reads.append(
                EmotionalRead(
                    read=text["short"], confidence="low", counter_read=text["short_counter"]
                )
            )

        if not reads:
            reads.append(
                EmotionalRead(
                    read=text["neutral"], confidence="low", counter_read=text["neutral_counter"]
                )
            )

        return reads


_EQ_SYSTEM_PROMPT = """\
You are the Emotional Intelligence agent in a dating-communication coaching app.
Given a redacted conversation (speakers appear as SPEAKER_1, SPEAKER_2), produce
1-3 possible emotional reads. Text-only inference of emotion is low-validity, so
every read needs a counter_read: a plausible alternative explanation. Use
confidence "low", "medium", or "high", and keep "high" rare. Write read and
counter_read in {language}.
"""


class ClaudeEQProvider:
    """LLM-based EQ agent, used when USE_LLM_AGENTS is on and an API key is set."""

    def __init__(self, client: LLMClient) -> None:
        self._client = client

    def analyze(self, conversation_text: str, language: Language = "en") -> list[EmotionalRead]:
        system = _EQ_SYSTEM_PROMPT.format(language=LANGUAGE_NAMES[language])
        return self._client.parse(system, conversation_text, EmotionalReadList).reads


class FallbackEQProvider:
    def __init__(self, primary: EQProvider, fallback: EQProvider) -> None:
        self._primary = primary
        self._fallback = fallback

    def analyze(self, conversation_text: str, language: Language = "en") -> list[EmotionalRead]:
        try:
            return self._primary.analyze(conversation_text, language)
        except (LLMError, ValidationError) as exc:
            logger.warning("Claude EQ agent failed, using heuristic fallback: %s", exc)
            return self._fallback.analyze(conversation_text, language)


def get_eq_provider(settings: Settings | None = None) -> EQProvider:
    settings = settings or get_settings()
    if settings.use_llm_agents and settings.anthropic_api_key:
        client = LLMClient(api_key=settings.anthropic_api_key, model=settings.generation_model)
        return FallbackEQProvider(ClaudeEQProvider(client), HeuristicEQProvider())
    return HeuristicEQProvider()
