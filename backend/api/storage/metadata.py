import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, List, Optional, Dict

from api.config import METADATA_DB_PATH


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id                  TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    model_id            TEXT NOT NULL,
    database_id         TEXT NOT NULL,
    prompt_id           TEXT,
    style_override      TEXT,
    augmentations_json  TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id                    TEXT PRIMARY KEY,
    session_id            TEXT NOT NULL,
    question              TEXT NOT NULL,
    sql_generated         TEXT,
    sql_executed          TEXT,
    result_columns_json   TEXT,
    result_rows_json      TEXT,
    result_row_count      INTEGER,
    result_truncated      INTEGER,
    natural_answer        TEXT,
    elapsed_total_s       REAL,
    elapsed_generation_s  REAL,
    elapsed_execution_s   REAL,
    elapsed_summary_s     REAL,
    applied_json          TEXT,
    error                 TEXT,
    error_explanation     TEXT,
    blocked_reason        TEXT,
    created_at            TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);

CREATE TABLE IF NOT EXISTS prompts (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    description     TEXT,
    style_base      TEXT,
    model_id        TEXT,
    system_prompt   TEXT,
    user_template   TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id                TEXT PRIMARY KEY,
    model_id          TEXT NOT NULL,
    database_id       TEXT NOT NULL,
    flags_json        TEXT,
    status            TEXT NOT NULL,
    total_questions   INTEGER,
    current_question  INTEGER,
    correct           INTEGER,
    accuracy          REAL,
    started_at        TEXT,
    completed_at      TEXT,
    result_file_path  TEXT
);

CREATE TABLE IF NOT EXISTS bookmarks (
    id          TEXT PRIMARY KEY,
    session_id  TEXT,
    message_id  TEXT,
    name        TEXT NOT NULL,
    tags        TEXT,
    created_at  TEXT NOT NULL
);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(METADATA_DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


_LIGHTWEIGHT_MIGRATIONS = (
    "ALTER TABLE messages ADD COLUMN error_explanation TEXT",
)


def init_db() -> None:
    METADATA_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _conn() as c:
        c.executescript(SCHEMA_SQL)
        for stmt in _LIGHTWEIGHT_MIGRATIONS:
            try:
                c.execute(stmt)
            except sqlite3.OperationalError:
                pass


def create_session(
    name: str, model_id: str, database_id: str,
    prompt_id: Optional[str] = None, style_override: Optional[str] = None,
    augmentations: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    sid = new_id()
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """INSERT INTO sessions
               (id, name, model_id, database_id, prompt_id, style_override,
                augmentations_json, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (sid, name, model_id, database_id, prompt_id, style_override,
             json.dumps(augmentations) if augmentations else None, now, now),
        )
    return get_session(sid)


def get_session(session_id: str) -> Optional[Dict[str, Any]]:
    with _conn() as c:
        row = c.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return _row_to_session(row) if row else None


def list_sessions(limit: int = 100) -> List[Dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_session(r) for r in rows]


def update_session(session_id: str, **fields) -> Optional[Dict[str, Any]]:
    if not fields:
        return get_session(session_id)

    valid_keys = {"name", "model_id", "database_id", "prompt_id",
                  "style_override", "augmentations_json"}
    if "augmentations" in fields:
        fields["augmentations_json"] = (
            json.dumps(fields.pop("augmentations")) if fields["augmentations"] else None
        )

    fields = {k: v for k, v in fields.items() if k in valid_keys}
    if not fields:
        return get_session(session_id)

    sets = ", ".join(f"{k} = ?" for k in fields.keys())
    values = list(fields.values()) + [_now_iso(), session_id]
    with _conn() as c:
        cur = c.execute(
            f"UPDATE sessions SET {sets}, updated_at = ? WHERE id = ?", values
        )
        if cur.rowcount == 0:
            return None
    return get_session(session_id)


def delete_session(session_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        return cur.rowcount > 0


def _row_to_session(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    if d.get("augmentations_json"):
        try:
            d["augmentations"] = json.loads(d["augmentations_json"])
        except Exception:
            d["augmentations"] = None
    else:
        d["augmentations"] = None
    d.pop("augmentations_json", None)
    return d


def create_prompt(
    name: str, user_template: str,
    description: Optional[str] = None, style_base: Optional[str] = None,
    model_id: Optional[str] = None, system_prompt: Optional[str] = None,
) -> Dict[str, Any]:
    pid = new_id()
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """INSERT INTO prompts
               (id, name, description, style_base, model_id,
                system_prompt, user_template, created_at, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (pid, name, description, style_base, model_id,
             system_prompt, user_template, now, now),
        )
    return get_prompt(pid)


def get_prompt(prompt_id: str) -> Optional[Dict[str, Any]]:
    with _conn() as c:
        row = c.execute("SELECT * FROM prompts WHERE id = ?", (prompt_id,)).fetchone()
    return dict(row) if row else None


def list_prompts(model_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn() as c:
        if model_id:
            rows = c.execute(
                "SELECT * FROM prompts WHERE model_id = ? OR model_id IS NULL ORDER BY created_at DESC",
                (model_id,),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT * FROM prompts ORDER BY created_at DESC"
            ).fetchall()
    return [dict(r) for r in rows]


def update_prompt(prompt_id: str, **fields) -> Optional[Dict[str, Any]]:
    valid_keys = {"name", "description", "style_base", "model_id",
                  "system_prompt", "user_template"}
    fields = {k: v for k, v in fields.items() if k in valid_keys}
    if not fields:
        return get_prompt(prompt_id)
    sets = ", ".join(f"{k} = ?" for k in fields.keys())
    values = list(fields.values()) + [_now_iso(), prompt_id]
    with _conn() as c:
        cur = c.execute(
            f"UPDATE prompts SET {sets}, updated_at = ? WHERE id = ?", values
        )
        if cur.rowcount == 0:
            return None
    return get_prompt(prompt_id)


def delete_prompt(prompt_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM prompts WHERE id = ?", (prompt_id,))
        return cur.rowcount > 0


def add_message(session_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    mid = new_id()
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """INSERT INTO messages (
                id, session_id, question, sql_generated, sql_executed,
                result_columns_json, result_rows_json, result_row_count,
                result_truncated, natural_answer,
                elapsed_total_s, elapsed_generation_s, elapsed_execution_s, elapsed_summary_s,
                applied_json, error, error_explanation, blocked_reason, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                mid, session_id, payload["question"],
                payload.get("sql_generated"), payload.get("sql_executed"),
                json.dumps(payload.get("result_columns", [])),
                json.dumps(payload.get("result_rows", [])),
                payload.get("result_row_count", 0),
                int(bool(payload.get("result_truncated"))),
                payload.get("natural_answer"),
                payload.get("elapsed_total_s"),
                payload.get("elapsed_generation_s"),
                payload.get("elapsed_execution_s"),
                payload.get("elapsed_summary_s"),
                json.dumps(payload.get("applied")) if payload.get("applied") else None,
                payload.get("error"),
                payload.get("error_explanation"),
                payload.get("blocked_reason"),
                now,
            ),
        )
        c.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
    return get_message(mid)


def get_message(message_id: str) -> Optional[Dict[str, Any]]:
    with _conn() as c:
        row = c.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return _row_to_message(row) if row else None


def list_messages(session_id: str, limit: int = 100) -> List[Dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [_row_to_message(r) for r in rows]


def get_recent_messages(session_id: str, n: int = 5) -> List[Dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at DESC LIMIT ?",
            (session_id, n),
        ).fetchall()
    out = [_row_to_message(r) for r in rows]
    return list(reversed(out))


def _row_to_message(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    for j_key, dest_key in (
        ("result_columns_json", "result_columns"),
        ("result_rows_json", "result_rows"),
        ("applied_json", "applied"),
    ):
        v = d.pop(j_key, None)
        if v:
            try:
                d[dest_key] = json.loads(v)
            except Exception:
                d[dest_key] = None
        else:
            d[dest_key] = None
    d["result_truncated"] = bool(d.get("result_truncated"))
    return d


def create_eval_run(
    model_id: str, database_id: str,
    flags: Optional[Dict[str, Any]] = None,
    total_questions: int = 0,
) -> Dict[str, Any]:
    rid = new_id()
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """INSERT INTO eval_runs
               (id, model_id, database_id, flags_json, status,
                total_questions, current_question, correct, accuracy,
                started_at, completed_at, result_file_path)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid, model_id, database_id, json.dumps(flags) if flags else None,
             "queued", total_questions, 0, 0, 0.0, now, None, None),
        )
    return get_eval_run(rid)


def get_eval_run(run_id: str) -> Optional[Dict[str, Any]]:
    with _conn() as c:
        row = c.execute("SELECT * FROM eval_runs WHERE id = ?", (run_id,)).fetchone()
    return _row_to_eval_run(row) if row else None


def list_eval_runs(limit: int = 100) -> List[Dict[str, Any]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT * FROM eval_runs ORDER BY started_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_eval_run(r) for r in rows]


def update_eval_run(run_id: str, **fields) -> Optional[Dict[str, Any]]:
    valid_keys = {
        "status", "total_questions", "current_question", "correct", "accuracy",
        "completed_at", "result_file_path",
    }
    fields = {k: v for k, v in fields.items() if k in valid_keys}
    if not fields:
        return get_eval_run(run_id)
    sets = ", ".join(f"{k} = ?" for k in fields.keys())
    values = list(fields.values()) + [run_id]
    with _conn() as c:
        cur = c.execute(f"UPDATE eval_runs SET {sets} WHERE id = ?", values)
        if cur.rowcount == 0:
            return None
    return get_eval_run(run_id)


def delete_eval_run(run_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM eval_runs WHERE id = ?", (run_id,))
        return cur.rowcount > 0


def _row_to_eval_run(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    if d.get("flags_json"):
        try:
            d["flags"] = json.loads(d["flags_json"])
        except Exception:
            d["flags"] = None
    else:
        d["flags"] = None
    d.pop("flags_json", None)
    return d


def create_bookmark(
    name: str,
    message_id: Optional[str] = None,
    session_id: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> Dict[str, Any]:
    bid = new_id()
    now = _now_iso()
    with _conn() as c:
        c.execute(
            """INSERT INTO bookmarks (id, session_id, message_id, name, tags, created_at)
               VALUES (?,?,?,?,?,?)""",
            (bid, session_id, message_id, name,
             json.dumps(tags) if tags else None, now),
        )
    return get_bookmark(bid)


def get_bookmark(bookmark_id: str) -> Optional[Dict[str, Any]]:
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM bookmarks WHERE id = ?", (bookmark_id,)
        ).fetchone()
    return _row_to_bookmark(row) if row else None


def list_bookmarks(
    session_id: Optional[str] = None,
    message_id: Optional[str] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    sql = "SELECT * FROM bookmarks"
    where = []
    params: List[Any] = []
    if session_id:
        where.append("session_id = ?")
        params.append(session_id)
    if message_id:
        where.append("message_id = ?")
        params.append(message_id)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with _conn() as c:
        rows = c.execute(sql, params).fetchall()
    return [_row_to_bookmark(r) for r in rows]


def delete_bookmark(bookmark_id: str) -> bool:
    with _conn() as c:
        cur = c.execute("DELETE FROM bookmarks WHERE id = ?", (bookmark_id,))
        return cur.rowcount > 0


def _row_to_bookmark(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    if d.get("tags"):
        try:
            d["tags"] = json.loads(d["tags"])
        except Exception:
            d["tags"] = []
    else:
        d["tags"] = []
    return d


init_db()
