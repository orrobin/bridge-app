import logging
import re
from typing import Protocol

from pydantic import ValidationError

from app.agents.analyst import LANGUAGE_NAMES
from app.core.config import Settings, get_settings
from app.core.language import Language
from app.core.llm_client import LLMClient, LLMError
from app.schemas.reasoning import StrategyOption, StrategyOutput

logger = logging.getLogger(__name__)

RetrievedChunk = tuple[str, str]  # (source_id, content)

# Explicit disinterest / a "no" -- the hard rule (SAD Phase 1.5/ADR): never offer
# a "keep pursuing" option once this is detected.
_DISINTEREST_PATTERNS = [
    r"\bnot interested\b",
    r"\bdon'?t think this is (a match|going to work)\b",
    r"\bstop (texting|messaging|contacting) me\b",
    r"\bi'?m not looking for (this|anything) right now\b",
    r"\bplease (stop|leave me alone)\b",
    r"\bnot feeling (a connection|this)\b",
    # Hebrew
    r"לא מעוניינ(?:ת|ים|ות)?",
    r"(?:תפסיק|תפסיקי) (?:לכתוב|לשלוח|להתקשר|לפנות)",
    r"(?:תעזוב|תעזבי) אותי",
    r"לא (?:מרגיש|מרגישה) (?:חיבור|קליק|את זה)",
    r"לא (?:חושב|חושבת) שזה (?:מתאים|יעבוד|הולך לעבוד)",
    r"זה לא מתאים לי",
    r"לא (?:מחפש|מחפשת) (?:משהו|קשר|את זה) (?:כרגע|עכשיו)",
    r"(?:בוא|בואי) (?:נעצור|נסיים) (?:כאן|פה)",
]

# Mutual, positive signals -- safe to suggest meeting up.
_MUTUAL_SIGNAL_PATTERNS = [
    r"\bwould love to (meet|hang out|grab)\b",
    r"\blet'?s (meet up|hang out|grab)\b",
    r"\bi'?m free (this|next) weekend\b",
    r"\bcan'?t wait to (meet|see) you\b",
    # Hebrew
    r"(?:אשמח|הייתי שמח|הייתי שמחה) (?:להיפגש|לצאת|לראות אותך|לשבת)",
    r"(?:בוא|בואי) (?:ניפגש|נצא|נשב)",
    r"(?:בא|מתחשק) (?:לי|לך) (?:להיפגש|לצאת|לשבת)",
    r"מתי (?:נפגשים|ניפגש|יוצאים)",
    r"(?:אני )?(?:פנוי|פנויה) (?:ב)?(?:סופ\"?ש|סוף השבוע|שישי|שבת)",
    r"(?:מחכה|מחכה כבר) (?:לראות אותך|להיפגש|לפגוש אותך)",
]


def detect_disinterest(conversation_text: str) -> bool:
    text = conversation_text.lower()
    return any(re.search(p, text) for p in _DISINTEREST_PATTERNS)


def detect_mutual_signals(conversation_text: str) -> bool:
    text = conversation_text.lower()
    return any(re.search(p, text) for p in _MUTUAL_SIGNAL_PATTERNS)


class StrategyProvider(Protocol):
    def generate(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
        reply_language: Language | None = None,
    ) -> StrategyOutput: ...


# Hebrew replies are written gender-neutral, since we don't know who the user is
# talking to (or as).
_REPLIES = {
    "en": {
        "close_1": "Thanks for being upfront with me -- I appreciate it. Wishing you well!",
        "close_2": "No worries at all, take care!",
        "curious": "That's really interesting -- what got you into that?",
        "relate": "Ha, I can relate to that more than you'd think.",
        "meet": "I'd love to grab coffee sometime this week if you're up for it!",
    },
    "he": {
        "close_1": "תודה על הכנות, באמת. בהצלחה בהכל!",
        "close_2": "הכל טוב, שיהיה המשך נעים!",
        "curious": "וואו, מעניין! איך הגעת לזה?",
        "relate": "חח, זה מוכר לי יותר ממה שנדמה",
        "meet": "יהיה נחמד לשבת על קפה השבוע, אם מתאים לך",
    },
}

_REASONS = {
    "en": {
        "close_1": (
            "A clear signal of disinterest is worth accepting gracefully rather than "
            "pushing back on or trying to negotiate."
        ),
        "close_2": "A short, low-pressure, respectful close.",
        "curious": "An authentic, curious follow-up that builds on what they said.",
        "relate": "A warm, genuine response that shares a little without oversharing.",
        "meet": (
            "Signals from both sides seem mutual and positive, so suggesting a "
            "low-pressure meetup is reasonable timing."
        ),
    },
    "he": {
        "close_1": "כשיש סימן ברור לחוסר עניין, עדיף לקבל אותו בכבוד ולא להתווכח או לנסות לשכנע.",
        "close_2": "סגירה קצרה, מכבדת ובלי לחץ.",
        "curious": "המשך סקרן ואמיתי שנבנה על מה שהצד השני סיפר.",
        "relate": "תגובה חמה וכנה שחושפת קצת עליך בלי להעמיס.",
        "meet": "נראה שהעניין הדדי ומשני הצדדים, אז הצעה קלילה להיפגש מגיעה בזמן סביר.",
    },
}


class HeuristicStrategyProvider:
    """Deterministic provider used when Claude isn't configured, and as the fallback.

    The disinterest/mutual-signal detection here is real (regex-based, Hebrew and
    English); what's basic is the reply wording, which Claude does much better.
    The hard safety rule (never suggest pursuing past a detected "no") is enforced
    regardless of which provider is active.
    """

    def generate(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
        reply_language: Language | None = None,
    ) -> StrategyOutput:
        replies = _REPLIES.get(reply_language or language, _REPLIES["en"])
        reasons = _REASONS.get(language, _REASONS["en"])
        disinterest_detected = detect_disinterest(conversation_text)
        mutual_signals_detected = detect_mutual_signals(conversation_text)
        citations = [source_id for source_id, _ in retrieved_context][:1]

        def option(key: str, is_meeting: bool = False) -> StrategyOption:
            return StrategyOption(
                message=replies[key],
                reasoning=reasons[key],
                citations=citations,
                is_meeting_suggestion=is_meeting,
            )

        if disinterest_detected:
            return StrategyOutput(
                options=[option("close_1"), option("close_2")],
                disinterest_detected=True,
                mutual_signals_detected=mutual_signals_detected,
            )

        options = [option("curious"), option("relate")]
        if mutual_signals_detected:
            options.append(option("meet", is_meeting=True))

        return StrategyOutput(
            options=options,
            disinterest_detected=False,
            mutual_signals_detected=mutual_signals_detected,
        )


_STRATEGY_SYSTEM_PROMPT = """\
You are the Dating Strategy agent in a dating-communication coaching app. Given
a redacted early-stage dating conversation (speakers appear as SPEAKER_1,
SPEAKER_2) and grounding context, write 2-3 authentic reply options the user
could send next, in the user's own voice and matching the tone and length of
the conversation. Each option has reasoning and citations (source ids taken only
from the provided context). Never write manipulative tactics (negging,
love-bombing, guilt-tripping, manufactured scarcity). HARD RULE: if the other
person has expressed disinterest or a "no", offer only graceful, respectful
close-out options -- nothing that pursues, argues, or pressures. If signals are
clearly mutual and positive, one option may suggest meeting up (mark
is_meeting_suggestion true). Never put names, phone numbers, or placeholders like
SPEAKER_1 inside a reply message. Write each reply message in {reply_language}
(Hebrew replies should be gender-neutral unless the conversation makes the
grammatical gender clear). Write each reasoning in {language}.
"""


class ClaudeStrategyProvider:
    """LLM-based Strategy agent, used when USE_LLM_AGENTS is on and an API key is set."""

    def __init__(self, client: LLMClient) -> None:
        self._client = client

    def generate(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
        reply_language: Language | None = None,
    ) -> StrategyOutput:
        context_block = "\n\n".join(f"[{sid}] {content}" for sid, content in retrieved_context)
        user_message = f"Conversation:\n{conversation_text}\n\nContext:\n{context_block}"
        system = _STRATEGY_SYSTEM_PROMPT.format(
            language=LANGUAGE_NAMES[language],
            reply_language=LANGUAGE_NAMES[reply_language or language],
        )
        output = self._client.parse(system, user_message, StrategyOutput)
        known_ids = {sid for sid, _ in retrieved_context}
        for option in output.options:
            option.citations = [c for c in option.citations if c in known_ids]
        return output


class FallbackStrategyProvider:
    """Claude first, heuristic on failure. Also enforces the hard disinterest rule
    structurally: if the deterministic detector sees a "no" that the model's output
    didn't acknowledge, the model's options are discarded in favor of graceful closes."""

    def __init__(self, primary: StrategyProvider, fallback: StrategyProvider) -> None:
        self._primary = primary
        self._fallback = fallback

    def generate(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
        reply_language: Language | None = None,
    ) -> StrategyOutput:
        try:
            output = self._primary.generate(
                conversation_text, retrieved_context, language, reply_language
            )
        except (LLMError, ValidationError) as exc:
            logger.warning("Claude strategy agent failed, using heuristic fallback: %s", exc)
            return self._fallback.generate(
                conversation_text, retrieved_context, language, reply_language
            )

        if detect_disinterest(conversation_text) and not output.disinterest_detected:
            logger.warning("Model missed a detected 'no'; replacing options with graceful closes")
            return self._fallback.generate(
                conversation_text, retrieved_context, language, reply_language
            )
        if output.disinterest_detected:
            for option in output.options:
                option.is_meeting_suggestion = False
        return output


def get_strategy_provider(settings: Settings | None = None) -> StrategyProvider:
    settings = settings or get_settings()
    if settings.use_llm_agents and settings.anthropic_api_key:
        client = LLMClient(api_key=settings.anthropic_api_key, model=settings.generation_model)
        return FallbackStrategyProvider(ClaudeStrategyProvider(client), HeuristicStrategyProvider())
    return HeuristicStrategyProvider()
