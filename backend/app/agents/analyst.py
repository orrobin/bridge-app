import logging
from typing import Protocol

from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.language import Language
from app.core.llm_client import LLMClient, LLMError
from app.schemas.reasoning import Hypothesis, HypothesisList

logger = logging.getLogger(__name__)

RetrievedChunk = tuple[str, str]  # (source_id, content)


class AnalystProvider(Protocol):
    def analyze(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
    ) -> list[Hypothesis]: ...


_TEXT = {
    "en": {
        "balance": (
            "There's a reasonably even back-and-forth in this conversation, which is "
            "generally a sign of mutual engagement."
        ),
        "too_short": "There isn't much conversation yet to draw a pattern from.",
        "balance_counter": (
            "Turn count alone doesn't capture tone, timing, or who initiated each "
            "topic -- a short thread can still be warm, and a long one can be flat."
        ),
        "questions": (
            "Questions are being asked in this thread, which is one marker of "
            "active listening rather than one-sided messaging."
        ),
        "questions_counter": (
            "Asking questions doesn't guarantee the replies actually engage with "
            "what the other person said -- that requires reading the content, not "
            "just counting question marks."
        ),
    },
    "he": {
        "balance": ("יש בשיחה הזאת הלוך ושוב מאוזן למדי, וזה בדרך כלל סימן למעורבות משני הצדדים."),
        "too_short": "עדיין אין מספיק שיחה כדי לזהות דפוס.",
        "balance_counter": (
            "מספר ההודעות לבדו לא מראה טון, תזמון או מי פתח כל נושא. "
            "גם שיחה קצרה יכולה להיות חמה, וגם שיחה ארוכה יכולה להיות שטוחה."
        ),
        "questions": ("נשאלות שאלות בשיחה, וזה אחד הסימנים להקשבה פעילה ולא להודעות חד-צדדיות."),
        "questions_counter": (
            "שאלות לא מבטיחות שהתשובות באמת מתייחסות למה שהצד השני כתב. "
            "את זה רואים בתוכן, לא בספירת סימני שאלה."
        ),
    },
}


class HeuristicAnalystProvider:
    """Deterministic provider used when Claude isn't configured, and as the fallback
    when a Claude call fails.

    Produces simple, always-hedged, always-cited hypotheses from surface signals
    (turn-taking balance, question-asking). This is intentionally conservative:
    confidence never exceeds "medium" and every claim carries counter-evidence,
    matching the "no scores-as-truth" rule.
    """

    def analyze(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
    ) -> list[Hypothesis]:
        text = _TEXT.get(language, _TEXT["en"])
        citations = [source_id for source_id, _ in retrieved_context]
        lines = [line for line in conversation_text.splitlines() if line.strip()]
        question_lines = [line for line in lines if "?" in line]

        hypotheses = [
            Hypothesis(
                claim=text["balance"] if len(lines) >= 2 else text["too_short"],
                confidence="low",
                counter_evidence=text["balance_counter"],
                citations=citations[:1],
            )
        ]

        if question_lines:
            hypotheses.append(
                Hypothesis(
                    claim=text["questions"],
                    confidence="low",
                    counter_evidence=text["questions_counter"],
                    citations=citations[:1],
                )
            )

        return hypotheses


LANGUAGE_NAMES = {"he": "Hebrew", "en": "English"}

_ANALYST_SYSTEM_PROMPT = """\
You are the Conversation Analyst in a dating-communication coaching app. The
user pasted a redacted early-stage dating conversation (speakers appear as
SPEAKER_1, SPEAKER_2; the user is one of them). Using the grounding context from
the knowledge base, produce 2-3 hypotheses about the communication patterns and
strengths in this conversation. Each hypothesis needs: a claim; a confidence of
"low", "medium", or "high" (never more certain than the evidence supports --
text-only inference is low-validity, so "high" should be rare); explicit
counter-evidence or an alternative explanation; and citations, which must be
source ids taken only from the provided context. Never express a claim as a
numeric score or as certain fact, and never profile the other person beyond
this conversation. Write claim and counter_evidence in {language}.
"""


class ClaudeAnalystProvider:
    """LLM-based Analyst, used when USE_LLM_AGENTS is on and an API key is set."""

    def __init__(self, client: LLMClient) -> None:
        self._client = client

    def analyze(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
    ) -> list[Hypothesis]:
        context_block = "\n\n".join(f"[{sid}] {content}" for sid, content in retrieved_context)
        user_message = f"Conversation:\n{conversation_text}\n\nContext:\n{context_block}"
        system = _ANALYST_SYSTEM_PROMPT.format(language=LANGUAGE_NAMES[language])
        result = self._client.parse(system, user_message, HypothesisList)
        known_ids = {sid for sid, _ in retrieved_context}
        for hypothesis in result.hypotheses:
            # Citations must point at real retrieved sources, never invented ids.
            hypothesis.citations = [c for c in hypothesis.citations if c in known_ids]
        return result.hypotheses


class FallbackAnalystProvider:
    """Tries the primary (Claude) provider and falls back to the heuristic one on failure."""

    def __init__(self, primary: AnalystProvider, fallback: AnalystProvider) -> None:
        self._primary = primary
        self._fallback = fallback

    def analyze(
        self,
        conversation_text: str,
        retrieved_context: list[RetrievedChunk],
        language: Language = "en",
    ) -> list[Hypothesis]:
        try:
            return self._primary.analyze(conversation_text, retrieved_context, language)
        except (LLMError, ValidationError) as exc:
            logger.warning("Claude analyst failed, using heuristic fallback: %s", exc)
            return self._fallback.analyze(conversation_text, retrieved_context, language)


def get_analyst_provider(settings: Settings | None = None) -> AnalystProvider:
    settings = settings or get_settings()
    if settings.use_llm_agents and settings.anthropic_api_key:
        client = LLMClient(api_key=settings.anthropic_api_key, model=settings.generation_model)
        return FallbackAnalystProvider(ClaudeAnalystProvider(client), HeuristicAnalystProvider())
    return HeuristicAnalystProvider()
