from typing import List, Optional, Dict, Any

from api.storage import metadata
from api.schemas.session import (
    SessionCreate, SessionUpdate, SessionSummary,
    SessionDetailResponse, MessageSummary,
)


class SessionNotFound(Exception):
    pass


def _auto_name(model_id: str, database_id: str) -> str:
    short_model = model_id.split("/")[-1].split(":")[0]
    short_db = database_id.replace("_", " ").title()
    return f"{short_db} — {short_model}"


def create(req: SessionCreate) -> SessionSummary:
    name = req.name or _auto_name(req.model_id, req.database_id)
    aug_dict = req.augmentations.model_dump() if req.augmentations else None
    raw = metadata.create_session(
        name=name,
        model_id=req.model_id,
        database_id=req.database_id,
        prompt_id=req.prompt_id,
        style_override=req.style_override,
        augmentations=aug_dict,
    )
    return _to_summary(raw)


def get(session_id: str) -> Optional[SessionSummary]:
    raw = metadata.get_session(session_id)
    return _to_summary(raw) if raw else None


def get_detail(session_id: str) -> Optional[SessionDetailResponse]:
    raw = metadata.get_session(session_id)
    if not raw:
        return None
    messages = metadata.list_messages(session_id)
    return SessionDetailResponse(
        **_to_summary(raw).model_dump(),
        messages=[_to_message_summary(m) for m in messages],
    )


def list_all(limit: int = 100) -> List[SessionSummary]:
    rows = metadata.list_sessions(limit=limit)
    return [_to_summary(r) for r in rows]


def update(session_id: str, req: SessionUpdate) -> Optional[SessionSummary]:
    fields = req.model_dump(exclude_none=True)
    raw = metadata.update_session(session_id, **fields)
    return _to_summary(raw) if raw else None


def delete(session_id: str) -> bool:
    return metadata.delete_session(session_id)


def _to_summary(raw: Dict[str, Any]) -> SessionSummary:
    aug = raw.get("augmentations")
    if isinstance(aug, dict):
        return SessionSummary(**{**raw, "augmentations": aug})
    return SessionSummary(**raw)


def _to_message_summary(raw: Dict[str, Any]) -> MessageSummary:
    return MessageSummary(
        id=raw["id"],
        session_id=raw["session_id"],
        question=raw["question"],
        sql_generated=raw.get("sql_generated"),
        sql_executed=raw.get("sql_executed"),
        result_columns=raw.get("result_columns") or [],
        result_rows=raw.get("result_rows") or [],
        result_row_count=raw.get("result_row_count") or 0,
        result_truncated=bool(raw.get("result_truncated")),
        natural_answer=raw.get("natural_answer"),
        applied=raw.get("applied"),
        error=raw.get("error"),
        error_explanation=raw.get("error_explanation"),
        blocked_reason=raw.get("blocked_reason"),
        created_at=raw["created_at"],
    )
