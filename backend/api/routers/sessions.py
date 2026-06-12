import json
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from api.schemas.session import (
    SessionCreate, SessionUpdate, SessionSummary,
    SessionListResponse, SessionDetailResponse,
)
from api.services import session_service, pipeline
from api.storage import metadata as md_store

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.post("", response_model=SessionSummary)
def create_session(req: SessionCreate):
    return session_service.create(req)


@router.get("", response_model=SessionListResponse)
def list_sessions(limit: int = Query(100, ge=1, le=500)):
    sessions = session_service.list_all(limit=limit)
    return SessionListResponse(sessions=sessions, total=len(sessions))


@router.get("/{session_id}", response_model=SessionDetailResponse)
def get_session(session_id: str):
    detail = session_service.get_detail(session_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    return detail


@router.put("/{session_id}", response_model=SessionSummary)
def update_session(session_id: str, req: SessionUpdate):
    updated = session_service.update(session_id, req)
    if updated is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    return updated


@router.delete("/{session_id}")
def delete_session(session_id: str):
    if not session_service.delete(session_id):
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")
    return {"deleted": True, "id": session_id}


_EXPORT_FORMATS = ("chatml", "alpaca", "bird", "raw")
_MIN_QUESTION_LEN = 8
_MIN_SQL_LEN     = 12

_CHATML_SYSTEM = (
    "You are an expert at writing SQLite SQL queries. Read the schema below "
    "and write a single SQL query that answers the user's question."
)
_ALPACA_INSTRUCTION = (
    "Given the database schema below, write a single SQLite SQL query that "
    "answers the user's question."
)


def _is_trainable(m: dict) -> bool:
    if m.get("error") or m.get("blocked_reason"):
        return False
    applied = m.get("applied") or {}
    if applied.get("style_used") == "general_chat":
        return False
    sql = (m.get("sql_executed") or m.get("sql_generated") or "").strip()
    q = (m.get("question") or "").strip()
    if len(sql) < _MIN_SQL_LEN or len(q) < _MIN_QUESTION_LEN:
        return False
    if not q.replace(" ", "").isalnum() and not any(c.isalpha() for c in q):
        return False
    return True


@router.get("/{session_id}/export")
def export_session(session_id: str, format: str = "chatml"):
    if format not in _EXPORT_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown format '{format}'. Use one of: {', '.join(_EXPORT_FORMATS)}",
        )

    sess = md_store.get_session(session_id)
    if sess is None:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found")

    messages = md_store.list_messages(session_id)
    usable = [m for m in messages if _is_trainable(m)]

    schema_ddl = ""
    if format in ("chatml", "alpaca"):
        try:
            db_path = pipeline.db_path_for(sess["database_id"])
            schema_ddl = pipeline.get_schema(db_path, "", "omnisql")
        except Exception:
            schema_ddl = ""

    lines = []
    for m in usable:
        sql = (m.get("sql_executed") or m.get("sql_generated") or "").strip()
        question = (m.get("question") or "").strip()
        answer = (m.get("natural_answer") or "").strip()

        if format == "chatml":
            user_content = (
                f"-- Database: {sess['database_id']}\n"
                f"-- Schema:\n{schema_ddl}\n\n"
                f"-- Question:\n{question}"
            )
            entry = {"messages": [
                {"role": "system",    "content": _CHATML_SYSTEM},
                {"role": "user",      "content": user_content},
                {"role": "assistant", "content": sql},
            ]}
        elif format == "alpaca":
            input_text = (
                f"Database: {sess['database_id']}\n\n"
                f"Schema:\n{schema_ddl}\n\n"
                f"Question: {question}"
            )
            entry = {
                "instruction": _ALPACA_INSTRUCTION,
                "input":  input_text,
                "output": sql,
            }
        elif format == "bird":
            entry = {
                "db_id":      sess["database_id"],
                "question":   question,
                "SQL":        sql,
                "evidence":   "",
                "difficulty": None,
            }
        else:  # raw
            entry = {
                "session_id":      session_id,
                "session_name":    sess["name"],
                "db_id":           sess["database_id"],
                "model_id":        sess["model_id"],
                "question":        question,
                "sql":             sql,
                "natural_answer":  answer,
                "created_at":      m.get("created_at"),
            }
        lines.append(json.dumps(entry, ensure_ascii=False))

    body = "\n".join(lines) + ("\n" if lines else "")
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in sess["name"])[:40] or "session"
    filename = f"{safe_name}-{format}.jsonl"

    return Response(
        content=body,
        media_type="application/jsonl",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Inkling-Examples":  str(len(lines)),
            "X-Inkling-Format":    format,
            "X-Inkling-Filtered":  str(len(messages) - len(usable)),
        },
    )
