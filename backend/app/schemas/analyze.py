import uuid
from typing import Literal

from pydantic import BaseModel

from app.schemas.reasoning import EmotionalRead, Hypothesis, StrategyOutput


class AnalyzeRequest(BaseModel):
    thread_id: uuid.UUID
    # Language explanations are written in. Suggested replies always follow the
    # conversation's own language. Defaults to the conversation's language.
    locale: Literal["he", "en"] | None = None


class SourceRef(BaseModel):
    id: str
    title: str


class AnalyzeResponse(BaseModel):
    safety_stopped: bool
    safety_message: str | None = None
    safety_category: str | None = None
    language: Literal["he", "en"] = "en"
    total_turns: int = 0
    analyzed_turns: int = 0
    hypotheses: list[Hypothesis] = []
    emotional_reads: list[EmotionalRead] = []
    strategy: StrategyOutput | None = None
    sources: list[SourceRef] = []
