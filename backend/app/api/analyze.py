from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import Orchestrator, RetrievedChunk
from app.api.deps import get_current_user, require_consent
from app.core.chat_parser import MAX_TURNS_ANALYZED
from app.core.language import detect_language
from app.core.rate_limit import rate_limit
from app.core.safety_resources import safety_stop_message
from app.db.session import get_db
from app.models.consent import ConsentRecord
from app.models.upload import UploadedChatData
from app.models.user import User
from app.rag.embeddings import get_embedding_provider
from app.rag.query_rewrite import english_retrieval_terms
from app.rag.retrieval import hybrid_search
from app.schemas.analyze import AnalyzeRequest, AnalyzeResponse, SourceRef

router = APIRouter(tags=["analyze"])

RETRIEVAL_TOP_K = 3


def _turns_to_text(redacted_turns: list[dict]) -> str:
    return "\n".join(f"{turn['speaker']}: {turn['text']}" for turn in redacted_turns)


class _Retriever:
    """Runs hybrid retrieval and remembers the titles of what it returned, so the
    response can name the sources the agents cited."""

    def __init__(self, db: Session) -> None:
        self._db = db
        self._embedder = get_embedding_provider()
        self.titles: dict[str, str] = {}

    def __call__(self, query: str) -> list[RetrievedChunk]:
        (query_embedding,) = self._embedder.embed([query])
        chunks = hybrid_search(self._db, query, query_embedding, top_k=RETRIEVAL_TOP_K)
        for chunk in chunks:
            self.titles[chunk.source_id] = chunk.title
        return [(chunk.source_id, chunk.content) for chunk in chunks]


def _cited_sources(result, titles: dict[str, str]) -> list[SourceRef]:
    cited: list[str] = []
    for item in [*result.hypotheses, *result.emotional_reads]:
        cited.extend(getattr(item, "citations", []) or [])
    if result.strategy is not None:
        for option in result.strategy.options:
            cited.extend(option.citations or [])
    seen: dict[str, SourceRef] = {}
    for source_id in cited:
        if source_id in titles and source_id not in seen:
            seen[source_id] = SourceRef(id=source_id, title=titles[source_id])
    return list(seen.values())


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    dependencies=[Depends(rate_limit("analyze", limit=20, window_seconds=3600))],
)
def analyze(
    payload: AnalyzeRequest,
    current_user: User = Depends(get_current_user),
    _consent: ConsentRecord = Depends(require_consent),
    db: Session = Depends(get_db),
) -> AnalyzeResponse:
    upload = (
        db.query(UploadedChatData)
        .filter(
            UploadedChatData.thread_id == payload.thread_id,
            UploadedChatData.user_id == current_user.id,
        )
        .order_by(UploadedChatData.created_at.desc())
        .first()
    )
    if upload is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No uploaded chat found for this thread_id -- upload one via POST /upload first",
        )

    all_turns = upload.redacted_turns
    # Long chats: the most recent turns carry the current dynamic, and capping keeps
    # cost and latency bounded.
    turns = all_turns[-MAX_TURNS_ANALYZED:]
    conversation_text = _turns_to_text(turns)
    conversation_language = detect_language(conversation_text)
    language = payload.locale or conversation_language

    # The corpus is English: add English concept terms for Hebrew cues so lexical
    # retrieval still finds relevant guidance.
    retrieval_query = conversation_text
    extra_terms = english_retrieval_terms(conversation_text)
    if extra_terms:
        retrieval_query = f"{conversation_text}\n{extra_terms}"

    retriever = _Retriever(db)
    orchestrator = Orchestrator(retrieve_fn=retriever)
    result = orchestrator.run(
        db,
        current_user.id,
        conversation_text,
        retrieval_query=retrieval_query,
        language=language,
    )

    base = {
        "language": language,
        "total_turns": len(all_turns),
        "analyzed_turns": len(turns),
    }

    if result.safety_stopped:
        category = result.safety_decision.category if result.safety_decision else "other"
        return AnalyzeResponse(
            safety_stopped=True,
            safety_message=safety_stop_message(category, language),
            safety_category=category,
            **base,
        )

    return AnalyzeResponse(
        safety_stopped=False,
        hypotheses=result.hypotheses,
        emotional_reads=result.emotional_reads,
        strategy=result.strategy,
        sources=_cited_sources(result, retriever.titles),
        **base,
    )
