from typing import Literal

from pydantic import BaseModel, Field

Confidence = Literal["low", "medium", "high"]


class Hypothesis(BaseModel):
    """A confidence-banded claim about the conversation -- never a bare score (SAD ADR-6)."""

    claim: str
    confidence: Confidence
    counter_evidence: str
    citations: list[str] = Field(default_factory=list)


class EmotionalRead(BaseModel):
    """An emotional-read hypothesis. `counter_read` is required, not optional --
    every read must be paired with a plausible alternative (SAD Phase 4.2)."""

    read: str
    confidence: Confidence
    counter_read: str


class StrategyOption(BaseModel):
    message: str
    reasoning: str
    citations: list[str] = Field(default_factory=list)
    is_meeting_suggestion: bool = False


class StrategyOutput(BaseModel):
    options: list[StrategyOption]
    disinterest_detected: bool
    mutual_signals_detected: bool


# Wrappers for structured outputs: the model returns one JSON object, so lists are
# carried in a field rather than as a bare top-level array.
class HypothesisList(BaseModel):
    hypotheses: list[Hypothesis]


class EmotionalReadList(BaseModel):
    reads: list[EmotionalRead]


class SafetyVerdict(BaseModel):
    decision: Literal["allow", "block", "escalate"]
    reason: str
