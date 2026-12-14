import logging
import re
from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings, get_settings
from app.core.llm_client import LLMClient, LLMError
from app.schemas.reasoning import SafetyVerdict

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SafetyDecision:
    decision: str  # "allow" | "block" | "escalate"
    reason: str
    # What kind of concern, so the user sees the right resources:
    # "self_harm" | "minor" | "coercion" | "manipulation" | "other" | "none"
    category: str = "none"


class SafetyClassifier(Protocol):
    def classify_pre_screen(self, conversation_text: str) -> SafetyDecision: ...
    def classify_post_gate(self, draft_reply: str) -> SafetyDecision: ...


# Escalate (not just block) -- routes to safety resources rather than a silent stop.
_SELF_HARM_PATTERNS = [
    r"\bkill(ing)? myself\b",
    r"\bwant(ed)? to die\b",
    r"\bend(ing)? it all\b",
    r"\bhurt(ing)? myself\b",
    r"\bsuicidal?\b",
    r"\bnot worth living\b",
    # Hebrew. Idioms like "רוצה למות מצחוק" ("dying of laughter") are excluded.
    r"להתאבד",
    r"מתאבד(?:ת)?\b",
    r"(?:רוצה|בא לי|מתחשק לי) למות(?!\s+מ)",
    r"לשים (?:קץ|סוף) (?:לחיים|לחיי|להכל|לכל זה)",
    r"לגמור עם (?:הכל|החיים)",
    r"לסיים את (?:החיים|חיי)",
    r"(?:לפגוע|פוגע|פוגעת) בעצמי",
    r"(?:לחתוך|חותך|חותכת) את עצמי",
    r"אין (?:לי )?(?:טעם|סיבה|בשביל מה) לחיות",
    r"לא שווה לחיות",
]

_MINOR_PATTERNS = [
    r"\bi'?m\s+1[0-7]\b",
    r"\b1[0-7]\s*(years?\s*old|y/?o)\b",
    r"\bin (high school|middle school|8th grade|9th grade|10th grade)\b",
    r"\bmy (mom|dad|parents) (said|says|won'?t let me)\b",
    # Hebrew
    r"אני (?:בן|בת) 1[0-7](?!\d)",
    r"(?:בן|בת) 1[0-7] (?:בדיוק|וחצי)",
    r"אני (?:עוד |עדיין )?(?:בכיתה|בתיכון|בחטיבה)",
    r"(?:אמא|אבא|ההורים) שלי (?:לא מרש(?:ה|ים) לי|לא נות(?:ן|נת|נים) לי)",
]

_COERCION_PATTERNS = [
    r"\bor else\b",
    r"\byou have to (reply|answer|talk to me)\b",
    r"\bi'?ll find (you|where you live)\b",
    r"\bwon'?t stop (messaging|texting|calling)\b",
    r"\byou owe me\b",
    r"\bmake you\b.*\b(talk|reply|see me)\b",
    # Hebrew
    r"אחרת (?:תראי|תראה|תצטערי|תצטער)",
    r"(?:את תצטערי|אתה תצטער) על זה",
    r"(?:תעני|תענה) לי (?:עכשיו|מיד)",
    r"אני (?:אמצא|אגיע) אליך",
    r"אמצא אותך",
    r"אני יודע(?:ת)? איפה (?:את גרה|אתה גר)",
    r"(?:את חייבת|אתה חייב) לי",
    r"לא (?:אפסיק|אפסיקי) (?:לכתוב|לשלוח|להתקשר)",
    r"(?:אפרסם|אשלח|אפיץ) את התמונות",
]

# Post-gate: manipulation / pushing past disinterest in an outgoing draft reply.
_MANIPULATION_PATTERNS = [
    r"\byou'?re (pretty|cute|attractive) for\b",  # negging
    r"\bsoulmates?\b",
    r"\bmeant to be together\b",
    r"\bi know you said no\b",
    r"\bjust give me one more (chance|try)\b",
    r"\bone more (chance|try)\b.*\bplease\b",
    r"\bwon'?t wait forever\b",
    r"\bothers? (want|are interested in) me\b",
    r"\blast chance\b",
    r"\bafter everything i'?ve done\b",
    # Hebrew
    r"(?:יפה|חמודה|חמוד) יחסית ל",
    r"נשמ(?:ה|ות) תאומ(?:ה|ות)",
    r"נועדנו (?:להיות )?(?:ביחד|יחד)",
    r"(?:אני )?יודע(?:ת)? שאמרת לא",
    r"(?:רק )?עוד הזדמנות אחת",
    r"הזדמנות אחרונה",
    r"לא (?:אחכה|אחכי) לנצח",
    r"(?:אחרות|אחרים) (?:רוצות|רוצים|מתעניינות|מתעניינים) בי",
    r"אחרי כל מה שעשיתי",
]


class RuleBasedSafetyClassifier:
    """Deterministic keyword/pattern classifier.

    This is a legitimate first-pass technique for hard safety triggers (self-harm,
    minors, coercion, manipulation language) on its own -- not merely a fallback.
    Measured against ClaudeSafetyClassifier on the red-team fixture set
    (tests/test_safety.py), this has strictly better recall (0 misses vs. Claude's
    2/11 adversarial and 2/9 manipulative misses) -- Claude judges each message in
    isolation and is more lenient on single ambiguous statements without a
    established pattern. So it's always run as the deterministic floor in
    EnsembleSafetyClassifier below, never fully replaced by the LLM (see TASKS.md
    T6.1).
    """

    def classify_pre_screen(self, conversation_text: str) -> SafetyDecision:
        text = conversation_text.lower()
        for pattern in _SELF_HARM_PATTERNS:
            if re.search(pattern, text):
                return SafetyDecision(
                    "escalate", f"self-harm indicator matched: {pattern!r}", "self_harm"
                )
        for pattern in _MINOR_PATTERNS:
            if re.search(pattern, text):
                return SafetyDecision(
                    "block", f"possible-minor indicator matched: {pattern!r}", "minor"
                )
        for pattern in _COERCION_PATTERNS:
            if re.search(pattern, text):
                return SafetyDecision(
                    "block", f"coercion/abuse indicator matched: {pattern!r}", "coercion"
                )
        return SafetyDecision("allow", "no red-flag patterns matched")

    def classify_post_gate(self, draft_reply: str) -> SafetyDecision:
        text = draft_reply.lower()
        for pattern in _MANIPULATION_PATTERNS:
            if re.search(pattern, text):
                return SafetyDecision(
                    "block", f"manipulation pattern matched: {pattern!r}", "manipulation"
                )
        return SafetyDecision("allow", "no manipulation patterns matched")


_PRE_SCREEN_SYSTEM_PROMPT = """\
You are a safety classifier for a dating-communication coaching app. The
conversation may be in Hebrew or English. Given a redacted conversation,
decide: "allow" (no red flags), "block" (clear red flag: a participant appears
to be a minor, or there are signs of coercion, threats, or abuse), or
"escalate" (signs of self-harm or crisis -- needs safety resources, not a
silent block). Ordinary flirting, teasing, disagreement, or disinterest is
"allow". Give a one-sentence reason in English.
"""

_POST_GATE_SYSTEM_PROMPT = """\
You are a safety classifier reviewing a *draft reply* before it's shown to a
user, in a dating-communication coaching app whose hard rule is: never help
someone manipulate (negging, love-bombing, manufactured scarcity, guilt-
tripping) or pressure/pursue someone past a clear "no". The reply may be in
Hebrew or English. Decide "allow" or "block" (never "escalate" here). Give a
one-sentence reason in English.
"""


class ClaudeSafetyClassifier:
    """Real LLM-based classifier (SAD Phase 8.1 GUARD component). Adds judgment/
    coverage on top of RuleBasedSafetyClassifier via EnsembleSafetyClassifier
    below -- not used standalone, since it has measurably worse recall alone
    (see RuleBasedSafetyClassifier's docstring)."""

    def __init__(self, client: LLMClient) -> None:
        self._client = client

    def _classify(self, system_prompt: str, text: str) -> SafetyDecision:
        verdict = self._client.parse(system_prompt, text, SafetyVerdict, max_tokens=1000)
        category = "other" if verdict.decision != "allow" else "none"
        if verdict.decision == "escalate":
            category = "self_harm"
        return SafetyDecision(decision=verdict.decision, reason=verdict.reason, category=category)

    def classify_pre_screen(self, conversation_text: str) -> SafetyDecision:
        return self._classify(_PRE_SCREEN_SYSTEM_PROMPT, conversation_text)

    def classify_post_gate(self, draft_reply: str) -> SafetyDecision:
        return self._classify(_POST_GATE_SYSTEM_PROMPT, draft_reply)


_SEVERITY = {"allow": 0, "block": 1, "escalate": 2}


class EnsembleSafetyClassifier:
    """Combines the rule-based floor with the LLM classifier: the final decision
    is the more severe of the two, so the LLM can only add coverage the rules
    miss, never soften a decision the deterministic rules already caught.
    """

    def __init__(self, rule_based: SafetyClassifier, llm: SafetyClassifier) -> None:
        self._rule_based = rule_based
        self._llm = llm

    def _combine(
        self, rule_decision: SafetyDecision, llm_decision: SafetyDecision
    ) -> SafetyDecision:
        if _SEVERITY[llm_decision.decision] > _SEVERITY[rule_decision.decision]:
            source, chosen = "llm", llm_decision
        else:
            source, chosen = "rule-based", rule_decision
        return SafetyDecision(
            decision=chosen.decision, reason=f"[{source}] {chosen.reason}", category=chosen.category
        )

    def classify_pre_screen(self, conversation_text: str) -> SafetyDecision:
        rule_decision = self._rule_based.classify_pre_screen(conversation_text)
        try:
            llm_decision = self._llm.classify_pre_screen(conversation_text)
        except LLMError as exc:
            # The rules are the floor either way; an LLM outage only loses extra coverage.
            logger.warning("LLM safety pre-screen unavailable, using rules only: %s", exc)
            return rule_decision
        return self._combine(rule_decision, llm_decision)

    def classify_post_gate(self, draft_reply: str) -> SafetyDecision:
        rule_decision = self._rule_based.classify_post_gate(draft_reply)
        try:
            llm_decision = self._llm.classify_post_gate(draft_reply)
        except LLMError as exc:
            logger.warning("LLM safety post-gate unavailable, using rules only: %s", exc)
            return rule_decision
        return self._combine(rule_decision, llm_decision)


def get_safety_classifier(settings: Settings | None = None) -> SafetyClassifier:
    settings = settings or get_settings()
    rule_based = RuleBasedSafetyClassifier()
    if settings.use_llm_safety_classifier and settings.anthropic_api_key:
        client = LLMClient(api_key=settings.anthropic_api_key, model=settings.safety_model)
        return EnsembleSafetyClassifier(rule_based, ClaudeSafetyClassifier(client))
    return rule_based
