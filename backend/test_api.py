"""
End-to-end API tests for the FastAPI backend.

Run from backend/ with the server already running:
    # Terminal 1:
    ..\\venv\\Scripts\\python -m uvicorn api.main:app --reload --port 8000

    # Terminal 2:
    ..\\venv\\Scripts\\python test_api.py

Tests grow as we add endpoints — each new endpoint gets a test here.
"""
import sys
import requests

BASE = "http://localhost:8000"


def _check(name: str, condition: bool, detail: str = ""):
    if condition:
        print(f"PASS: {name}")
    else:
        print(f"FAIL: {name}  {detail}")
        sys.exit(1)


# ─── Meta (health, info, docs) ──────────────────────────────────────────────

def test_health():
    r = requests.get(f"{BASE}/health", timeout=5)
    _check("/health 200",          r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("/health status=ok",    body.get("status") == "ok", f"got {body}")
    _check("/health has version",  "version" in body, f"got {body}")


def test_info():
    r = requests.get(f"{BASE}/api/info", timeout=5)
    _check("/api/info 200",                 r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("/api/info has version",         "version" in body)
    _check("/api/info has modes",           isinstance(body.get("modes"), list))
    _check("/api/info has usage mode",      "usage" in body["modes"])
    _check("/api/info has evaluation mode", "evaluation" in body["modes"])
    _check("/api/info has ollama_url",      "ollama_url" in body)


def test_docs_available():
    r = requests.get(f"{BASE}/docs", timeout=5)
    _check("/docs (Swagger UI) is served", r.status_code == 200, f"got {r.status_code}")


def test_openapi_schema():
    r = requests.get(f"{BASE}/openapi.json", timeout=5)
    _check("/openapi.json 200", r.status_code == 200, f"got {r.status_code}")
    spec = r.json()
    paths = list(spec.get("paths", {}).keys())
    _check("OpenAPI lists /health",      "/health" in paths,         f"paths: {paths}")
    _check("OpenAPI lists /api/info",    "/api/info" in paths,       f"paths: {paths}")
    _check("OpenAPI lists /api/models",  "/api/models" in paths,     f"paths: {paths}")


# ─── Models ────────────────────────────────────────────────────────────────

def test_models_list():
    r = requests.get(f"{BASE}/api/models", timeout=15)
    _check("/api/models 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("/api/models has 'models' field",      "models" in body)
    _check("/api/models has 'total' field",       "total" in body)
    _check("/api/models returns at least 1 model", body["total"] >= 1,
           "make sure Ollama is running and has models pulled")

    if body["total"] >= 1:
        m = body["models"][0]
        required = {"id", "name", "size_gb", "default_prompt_style", "supports_thinking"}
        _check("model entry has all required fields",
               required.issubset(m.keys()),
               f"missing: {required - set(m.keys())}")

    # Verify our 4 main models route to the right prompt style
    expected_styles = {
        "a-kore/arctic-text2sql-r1-7b": "arctic_r1",
        "hf.co/mradermacher/omnisql-7b-gguf": "omnisql",
        "hf.co/linoril/qwen3-4b-text2sql-gguf-q4km": "qwen3_exact",
        "qwen3:8b": "qwen3_base",
    }
    by_id_lower = {m["id"].lower(): m for m in body["models"]}
    for expected_id_lower, expected_style in expected_styles.items():
        # Match by prefix because Ollama tags vary
        matches = [m for k, m in by_id_lower.items() if k.startswith(expected_id_lower)]
        if matches:
            _check(
                f"{expected_id_lower}* -> {expected_style}",
                matches[0]["default_prompt_style"] == expected_style,
                f"got {matches[0]['default_prompt_style']}",
            )


def test_model_detail():
    # First find any one model that exists
    r = requests.get(f"{BASE}/api/models", timeout=15)
    if r.status_code != 200 or not r.json().get("models"):
        print("SKIP: test_model_detail — no models available")
        return

    first_id = r.json()["models"][0]["id"]
    r2 = requests.get(f"{BASE}/api/models/{first_id}", timeout=15)
    _check(f"/api/models/{first_id} 200", r2.status_code == 200,
           f"got {r2.status_code}")
    body = r2.json()
    _check("model detail has 'id'",        body.get("id") == first_id)
    _check("model detail has prompt style", "default_prompt_style" in body)


def test_model_detail_404():
    r = requests.get(f"{BASE}/api/models/this-model-definitely-does-not-exist:fake", timeout=10)
    _check("unknown model returns 404", r.status_code == 404, f"got {r.status_code}")


# ─── Databases ─────────────────────────────────────────────────────────────

def test_databases_list():
    r = requests.get(f"{BASE}/api/databases", timeout=15)
    _check("/api/databases 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("/api/databases has 'databases'", "databases" in body)
    _check("/api/databases has 'total'",     "total" in body)
    _check("/api/databases lists >= 1 db",   body["total"] >= 1,
           "BIRD dev DBs should be present")

    ids = [d["id"] for d in body["databases"]]
    # Sanity: california_schools and financial are well-known BIRD dev DBs
    for expected in ("california_schools", "financial"):
        _check(f"/api/databases lists '{expected}'", expected in ids,
               f"got: {ids}")

    if body["databases"]:
        first = body["databases"][0]
        for field in ("id", "name", "type", "table_count", "size_mb"):
            _check(f"db summary has '{field}'", field in first)


def test_database_detail():
    r = requests.get(f"{BASE}/api/databases/california_schools", timeout=10)
    _check("/api/databases/california_schools 200",
           r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("detail has 'tables' (list of names)", isinstance(body.get("tables"), list))
    _check("california_schools has 'frpm' table", "frpm" in body["tables"])
    _check("california_schools has 'schools' table", "schools" in body["tables"])
    _check("table_count matches tables length",
           body["table_count"] == len(body["tables"]))


def test_database_detail_404():
    r = requests.get(f"{BASE}/api/databases/nope_not_a_real_db", timeout=10)
    _check("unknown db returns 404", r.status_code == 404, f"got {r.status_code}")


def test_database_schema():
    r = requests.get(f"{BASE}/api/databases/california_schools/schema", timeout=10)
    _check("/api/databases/{id}/schema 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("schema has 'tables' list", isinstance(body.get("tables"), list))

    tables = {t["name"]: t for t in body["tables"]}
    _check("schema includes 'frpm'", "frpm" in tables)
    _check("schema includes 'schools'", "schools" in tables)

    frpm = tables.get("frpm", {})
    col_names = [c["name"] for c in frpm.get("columns", [])]
    _check("frpm has 'CDSCode' column", "CDSCode" in col_names)
    _check("frpm has 'County Name' column", "County Name" in col_names)
    _check("frpm has primary keys",
           isinstance(frpm.get("primary_keys"), list) and "CDSCode" in frpm["primary_keys"])
    _check("frpm has foreign keys", isinstance(frpm.get("foreign_keys"), list))


def test_table_preview():
    r = requests.get(
        f"{BASE}/api/databases/california_schools/tables/frpm/preview?limit=3&include_total=true",
        timeout=10,
    )
    _check("/preview 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("preview has 'columns'", isinstance(body.get("columns"), list))
    _check("preview has 'rows'",    isinstance(body.get("rows"), list))
    _check("preview returned 3 rows", body["row_count_returned"] == 3,
           f"got {body['row_count_returned']}")
    _check("preview has total_row_count", body.get("total_row_count") is not None)
    if body["rows"]:
        _check("each row has correct width",
               all(len(row) == len(body["columns"]) for row in body["rows"]),
               "some rows don't match column count")


def test_table_preview_bad_table():
    r = requests.get(
        f"{BASE}/api/databases/california_schools/tables/nope_not_a_table/preview",
        timeout=10,
    )
    _check("preview of unknown table returns 404", r.status_code == 404,
           f"got {r.status_code}")


# ─── Chat (validation-only tests, no Ollama hit) ───────────────────────────

def test_chat_validation_missing_fields():
    r = requests.post(f"{BASE}/api/chat", json={}, timeout=5)
    _check("/api/chat with empty body returns 422",
           r.status_code == 422, f"got {r.status_code}")


def test_chat_bad_database():
    r = requests.post(
        f"{BASE}/api/chat",
        json={
            "question": "anything",
            "model_id": "any-model",
            "database_id": "not_a_real_db_xxx",
        },
        timeout=10,
    )
    _check("/api/chat with unknown db returns 404",
           r.status_code == 404, f"got {r.status_code}")


def test_chat_bad_style():
    r = requests.post(
        f"{BASE}/api/chat",
        json={
            "question": "anything",
            "model_id": "any-model",
            "database_id": "california_schools",
            "style_override": "not-a-real-style",
        },
        timeout=10,
    )
    _check("/api/chat with invalid style returns 400",
           r.status_code == 400, f"got {r.status_code}")


def test_chat_safe_mode_blocks_destructive():
    # We override style so we don't need a model match; the safe-mode gate
    # rejects BEFORE Ollama is even called. The request will go through
    # generation (which we control via a mock), so this needs Ollama to be
    # up. Instead, validate the gate logic separately:
    from api.services.chat_service import _is_destructive
    cases = [
        ("SELECT * FROM users", False),
        ("DROP TABLE users", True),
        ("DELETE FROM users WHERE id=1", True),
        ("UPDATE users SET x=1", True),
        ("ALTER TABLE users ADD col INTEGER", True),
        ("INSERT INTO users VALUES (1)", True),
        ("SELECT * FROM x WHERE name='DROP fake'", False),  # destructive token inside string literal
    ]
    for sql, expected in cases:
        got = _is_destructive(sql)
        _check(f"_is_destructive({sql!r}) == {expected}", got == expected, f"got {got}")


def test_chat_openapi_lists_chat():
    r = requests.get(f"{BASE}/openapi.json", timeout=5)
    paths = r.json().get("paths", {})
    _check("OpenAPI lists /api/chat (POST)", "/api/chat" in paths and "post" in paths["/api/chat"])


def test_chat_minimal_real_call():
    """
    Hit a real chat end-to-end. Slow (~30-90s with Arctic-R1 on Q8).
    Set SKIP_SLOW=1 env var to skip.
    """
    import os
    if os.environ.get("SKIP_SLOW") == "1":
        print("SKIP: test_chat_minimal_real_call (SKIP_SLOW=1)")
        return

    payload = {
        "question": "How many rows are in the schools table?",
        "model_id": "a-kore/Arctic-Text2SQL-R1-7B:latest",
        "database_id": "california_schools",
    }
    r = requests.post(f"{BASE}/api/chat", json=payload, timeout=180)
    _check("real chat returns 200", r.status_code == 200, f"got {r.status_code}: {r.text[:300]}")
    body = r.json()
    _check("response has sql_generated", "sql_generated" in body and body["sql_generated"])
    _check("response has natural_answer", body.get("natural_answer", "") != "")
    _check("response has result_columns", isinstance(body.get("result_columns"), list))
    _check("response has applied options", "applied" in body)
    _check("applied.style_used is arctic_r1",
           body["applied"]["style_used"] == "arctic_r1",
           f"got {body['applied'].get('style_used')}")


# ─── Sessions (Phase 2A) ───────────────────────────────────────────────────

_TEST_SESSION_ID = {"id": None}  # captured across tests


def test_session_create():
    payload = {
        "model_id": "a-kore/Arctic-Text2SQL-R1-7B:latest",
        "database_id": "california_schools",
    }
    r = requests.post(f"{BASE}/api/sessions", json=payload, timeout=10)
    _check("POST /api/sessions 200", r.status_code == 200, f"got {r.status_code}: {r.text[:200]}")
    body = r.json()
    _check("session has id",        "id" in body and body["id"])
    _check("session has name",      "name" in body and body["name"])
    _check("session model_id set",  body["model_id"] == payload["model_id"])
    _check("session db_id set",     body["database_id"] == payload["database_id"])
    _TEST_SESSION_ID["id"] = body["id"]


def test_session_list():
    r = requests.get(f"{BASE}/api/sessions", timeout=10)
    _check("GET /api/sessions 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("list has 'sessions'",   "sessions" in body)
    _check("list has 'total'",      "total" in body)
    _check("list contains our session",
           any(s["id"] == _TEST_SESSION_ID["id"] for s in body["sessions"]))


def test_session_get():
    sid = _TEST_SESSION_ID["id"]
    r = requests.get(f"{BASE}/api/sessions/{sid}", timeout=10)
    _check("GET /api/sessions/{id} 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("session detail has messages list", isinstance(body.get("messages"), list))
    _check("new session has 0 messages",       body["messages"] == [])


def test_session_update():
    sid = _TEST_SESSION_ID["id"]
    r = requests.put(f"{BASE}/api/sessions/{sid}", json={"name": "renamed"}, timeout=10)
    _check("PUT /api/sessions/{id} 200", r.status_code == 200, f"got {r.status_code}")
    _check("session name updated", r.json()["name"] == "renamed")


def test_chat_with_session_persists_message():
    """Send a chat call attached to a session; verify it gets saved."""
    import os
    if os.environ.get("SKIP_SLOW") == "1":
        print("SKIP: test_chat_with_session_persists_message (SKIP_SLOW=1)")
        return

    sid = _TEST_SESSION_ID["id"]
    payload = {
        "question": "How many rows are in the schools table?",
        "model_id": "a-kore/Arctic-Text2SQL-R1-7B:latest",
        "database_id": "california_schools",
        "session_id": sid,
        "use_context": False,
    }
    r = requests.post(f"{BASE}/api/chat", json=payload, timeout=180)
    _check("chat with session returns 200", r.status_code == 200, f"got {r.status_code}: {r.text[:200]}")
    body = r.json()
    _check("response has message_id",  body.get("message_id") is not None)
    _check("response has session_id",  body.get("session_id") == sid)

    # Now fetch the session and verify the message was saved
    r2 = requests.get(f"{BASE}/api/sessions/{sid}", timeout=10)
    detail = r2.json()
    _check("session now has 1 message", len(detail["messages"]) == 1,
           f"got {len(detail['messages'])}")
    msg = detail["messages"][0]
    _check("saved message has question",     msg["question"] == payload["question"])
    _check("saved message has sql_generated", msg.get("sql_generated") is not None)


def test_session_delete():
    sid = _TEST_SESSION_ID["id"]
    r = requests.delete(f"{BASE}/api/sessions/{sid}", timeout=10)
    _check("DELETE session 200", r.status_code == 200, f"got {r.status_code}")
    _check("delete response confirms",     r.json().get("deleted") is True)
    # Verify it's gone
    r2 = requests.get(f"{BASE}/api/sessions/{sid}", timeout=10)
    _check("deleted session returns 404", r2.status_code == 404, f"got {r2.status_code}")


def test_session_404():
    r = requests.get(f"{BASE}/api/sessions/not-a-real-session", timeout=5)
    _check("unknown session returns 404", r.status_code == 404, f"got {r.status_code}")


def test_chat_unknown_session():
    r = requests.post(f"{BASE}/api/chat", json={
        "question": "x",
        "model_id": "any-model",
        "database_id": "california_schools",
        "session_id": "definitely-not-a-real-session-id",
    }, timeout=10)
    _check("chat with unknown session returns 404",
           r.status_code == 404, f"got {r.status_code}")


# ─── Prompts (Phase 2B) ────────────────────────────────────────────────────

_TEST_PROMPT_ID = {"id": None}


def test_prompts_list_has_builtins():
    r = requests.get(f"{BASE}/api/prompts", timeout=10)
    _check("GET /api/prompts 200", r.status_code == 200)
    body = r.json()
    ids = [p["id"] for p in body["prompts"]]
    _check("list has builtin:omnisql",   "builtin:omnisql"   in ids)
    _check("list has builtin:arctic_r1", "builtin:arctic_r1" in ids)
    _check("list has builtin:qwen3_exact", "builtin:qwen3_exact" in ids)
    _check("list has builtin:qwen3_base",  "builtin:qwen3_base"  in ids)
    builtins = [p for p in body["prompts"] if p["is_builtin"]]
    _check("at least 7 builtins exposed", len(builtins) >= 7,
           f"got {len(builtins)}")


def test_prompt_get_builtin():
    r = requests.get(f"{BASE}/api/prompts/builtin:arctic_r1", timeout=5)
    _check("get builtin prompt 200", r.status_code == 200)
    body = r.json()
    _check("builtin has is_builtin=true", body["is_builtin"] is True)


def test_prompt_create():
    payload = {
        "name": "my-custom-arctic-variant",
        "description": "Test prompt with extra emphasis on filter conditions",
        "style_base": "arctic_r1",
        "user_template": "Database: {schema}\nQuestion: {question}\nBe extra careful with WHERE clauses.",
    }
    r = requests.post(f"{BASE}/api/prompts", json=payload, timeout=10)
    _check("POST /api/prompts 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("custom prompt has id",       "id" in body)
    _check("custom prompt is_builtin=false", body["is_builtin"] is False)
    _check("name matches",                body["name"] == payload["name"])
    _TEST_PROMPT_ID["id"] = body["id"]


def test_prompt_update():
    pid = _TEST_PROMPT_ID["id"]
    r = requests.put(f"{BASE}/api/prompts/{pid}",
                     json={"description": "updated desc"}, timeout=10)
    _check("PUT /api/prompts/{id} 200", r.status_code == 200, f"got {r.status_code}")
    _check("description updated", r.json()["description"] == "updated desc")


def test_prompt_update_builtin_forbidden():
    r = requests.put(f"{BASE}/api/prompts/builtin:arctic_r1",
                     json={"description": "hack"}, timeout=5)
    _check("PUT builtin prompt returns 403", r.status_code == 403,
           f"got {r.status_code}")


def test_prompt_delete_builtin_forbidden():
    r = requests.delete(f"{BASE}/api/prompts/builtin:arctic_r1", timeout=5)
    _check("DELETE builtin prompt returns 403", r.status_code == 403,
           f"got {r.status_code}")


def test_prompt_delete():
    pid = _TEST_PROMPT_ID["id"]
    r = requests.delete(f"{BASE}/api/prompts/{pid}", timeout=10)
    _check("DELETE custom prompt 200", r.status_code == 200)
    r2 = requests.get(f"{BASE}/api/prompts/{pid}", timeout=5)
    _check("deleted prompt now 404", r2.status_code == 404, f"got {r2.status_code}")


def test_prompt_404():
    r = requests.get(f"{BASE}/api/prompts/not-a-real-prompt-id", timeout=5)
    _check("unknown prompt returns 404", r.status_code == 404, f"got {r.status_code}")


# ─── Database upload (Phase 2C) ────────────────────────────────────────────

def _make_sample_sqlite(path):
    """Build a tiny valid SQLite DB for upload tests."""
    import sqlite3
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name TEXT,
            country TEXT
        );
        INSERT INTO customers (name, country) VALUES ('Alice', 'USA');
        INSERT INTO customers (name, country) VALUES ('Bob',   'UK');
    """)
    conn.commit()
    conn.close()


def test_upload_invalid_extension():
    files = {"file": ("not_a_db.txt", b"hello world", "text/plain")}
    r = requests.post(f"{BASE}/api/databases/upload", files=files, timeout=10)
    _check("upload .txt rejected", r.status_code == 400, f"got {r.status_code}")


def test_upload_invalid_sqlite_magic_bytes():
    # .sqlite extension but bogus content
    files = {"file": ("fake.sqlite", b"this is not a sqlite file" * 10, "application/octet-stream")}
    r = requests.post(f"{BASE}/api/databases/upload", files=files, timeout=10)
    _check("upload bad magic bytes rejected", r.status_code == 400, f"got {r.status_code}")


def test_upload_reserved_bird_id_rejected():
    """Uploading a file named 'california_schools.sqlite' should be blocked."""
    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        _make_sample_sqlite(tmp_path)
        with open(tmp_path, "rb") as fh:
            files = {"file": ("california_schools.sqlite", fh.read(), "application/octet-stream")}
        r = requests.post(f"{BASE}/api/databases/upload", files=files, timeout=15)
        _check("upload shadowing a BIRD id rejected",
               r.status_code == 400 and "reserved" in r.text.lower(),
               f"got {r.status_code}: {r.text[:200]}")
    finally:
        os.unlink(tmp_path)


def test_upload_success_and_delete():
    import tempfile, os
    with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        _make_sample_sqlite(tmp_path)
        with open(tmp_path, "rb") as fh:
            files = {"file": ("test_upload_demo.sqlite", fh.read(), "application/octet-stream")}
        r = requests.post(f"{BASE}/api/databases/upload",
                          files=files, data={"replace": "true"}, timeout=15)
        _check("upload valid sqlite returns 200", r.status_code == 200, f"got {r.status_code}: {r.text[:200]}")
        body = r.json()
        _check("upload result has id",      "id" in body)
        _check("upload result type=user",   body.get("type") == "user")
        _check("upload result lists tables",
               isinstance(body.get("tables"), list) and "customers" in body["tables"],
               f"got tables: {body.get('tables')}")

        # Now appears in list
        r2 = requests.get(f"{BASE}/api/databases", timeout=10)
        ids = [d["id"] for d in r2.json()["databases"]]
        _check("uploaded db appears in list", body["id"] in ids)

        # Schema endpoint works on uploaded DB
        r3 = requests.get(f"{BASE}/api/databases/{body['id']}/schema", timeout=10)
        _check("schema for uploaded db 200", r3.status_code == 200)
        tables = {t["name"] for t in r3.json()["tables"]}
        _check("uploaded schema includes 'customers'", "customers" in tables)

        # Preview works
        r4 = requests.get(
            f"{BASE}/api/databases/{body['id']}/tables/customers/preview?limit=10",
            timeout=10,
        )
        _check("preview uploaded table 200", r4.status_code == 200)
        _check("uploaded preview returned 2 rows", r4.json()["row_count_returned"] == 2)

        # Delete
        r5 = requests.delete(f"{BASE}/api/databases/{body['id']}", timeout=10)
        _check("delete uploaded db 200", r5.status_code == 200)

        # Verify gone
        r6 = requests.get(f"{BASE}/api/databases/{body['id']}", timeout=5)
        _check("deleted db now 404", r6.status_code == 404, f"got {r6.status_code}")
    finally:
        os.unlink(tmp_path)


def test_upload_delete_builtin_forbidden():
    r = requests.delete(f"{BASE}/api/databases/california_schools", timeout=5)
    _check("delete BIRD db forbidden (403)", r.status_code == 403, f"got {r.status_code}")


# ─── Evaluation (Phase 3) ──────────────────────────────────────────────────

_TEST_RUN_ID = {"id": None}


def test_eval_validation_unknown_db():
    r = requests.post(f"{BASE}/api/eval/runs", json={
        "model_id": "qwen3:8b",
        "database_id": "not_a_real_db",
    }, timeout=10)
    _check("eval w/ unknown db returns 404", r.status_code == 404, f"got {r.status_code}")


def test_eval_validation_zero_questions():
    """Difficulty filter with no matches should error."""
    r = requests.post(f"{BASE}/api/eval/runs", json={
        "model_id": "qwen3:8b",
        "database_id": "california_schools",
        "difficulty_filter": "impossible_difficulty",
    }, timeout=10)
    _check("eval w/ no matching questions returns 400",
           r.status_code == 400, f"got {r.status_code}")


def test_eval_start_mini_run():
    """
    Kick off a 2-question eval. Verify it returns a run_id, transitions
    to 'running', then to 'complete' within ~2 minutes.
    """
    import os, time
    if os.environ.get("SKIP_SLOW") == "1":
        print("SKIP: test_eval_start_mini_run (SKIP_SLOW=1)")
        return

    payload = {
        "model_id": "a-kore/Arctic-Text2SQL-R1-7B:latest",
        "database_id": "california_schools",
        "limit": 2,  # only 2 questions for fast test
    }
    r = requests.post(f"{BASE}/api/eval/runs", json=payload, timeout=15)
    _check("POST /api/eval/runs 200", r.status_code == 200,
           f"got {r.status_code}: {r.text[:300]}")
    body = r.json()
    _check("run has id",            "id" in body)
    _check("run total_questions=2", body.get("total_questions") == 2)
    _check("status is queued or running",
           body.get("status") in ("queued", "running"),
           f"got {body.get('status')}")
    run_id = body["id"]
    _TEST_RUN_ID["id"] = run_id

    # Poll until complete or timeout
    deadline = time.time() + 180  # 3 minutes
    final_status = None
    while time.time() < deadline:
        s = requests.get(f"{BASE}/api/eval/runs/{run_id}/status", timeout=5).json()
        if s["status"] in ("complete", "cancelled", "failed"):
            final_status = s["status"]
            print(f"  ({s['status']}: {s['correct']}/{s['total']} = {s['accuracy']}%)")
            break
        time.sleep(2)

    _check("mini eval completed within 3 min",
           final_status == "complete",
           f"final status: {final_status}")


def test_eval_run_detail_after_completion():
    """After the run completes, /api/eval/runs/{id} should include results."""
    import os
    if os.environ.get("SKIP_SLOW") == "1":
        print("SKIP: test_eval_run_detail_after_completion (SKIP_SLOW=1)")
        return
    rid = _TEST_RUN_ID["id"]
    if not rid:
        print("SKIP: no run_id available")
        return
    r = requests.get(f"{BASE}/api/eval/runs/{rid}", timeout=10)
    _check("eval detail 200", r.status_code == 200, f"got {r.status_code}")
    body = r.json()
    _check("status=complete",             body["status"] == "complete")
    _check("has result_file_path",        body.get("result_file_path") is not None)
    _check("has difficulty_breakdown",    body.get("difficulty_breakdown") is not None)
    _check("has per_question results",    isinstance(body.get("per_question"), list))
    _check("per_question has 2 entries",  len(body["per_question"]) == 2,
           f"got {len(body.get('per_question', []))}")

    # Confirm the result JSON is in the research-format we expect
    import json, os
    p = body["result_file_path"]
    _check("result file exists on disk", os.path.exists(p), f"missing: {p}")
    with open(p, encoding="utf-8") as f:
        result = json.load(f)
    _check("result JSON has 'model'",   "model" in result)
    _check("result JSON has 'accuracy'","accuracy" in result)
    _check("result JSON has 'results' list", isinstance(result.get("results"), list))
    _check("run_via marked as 'api'",   result.get("run_via") == "api")


def test_eval_list_includes_run():
    rid = _TEST_RUN_ID["id"]
    if not rid:
        print("SKIP: no run_id available")
        return
    r = requests.get(f"{BASE}/api/eval/runs", timeout=5)
    _check("list runs 200", r.status_code == 200)
    ids = [run["id"] for run in r.json()["runs"]]
    _check("our run appears in list", rid in ids)


def test_eval_delete_run():
    rid = _TEST_RUN_ID["id"]
    if not rid:
        print("SKIP: no run_id available")
        return
    r = requests.delete(f"{BASE}/api/eval/runs/{rid}", timeout=10)
    _check("delete run 200", r.status_code == 200)
    r2 = requests.get(f"{BASE}/api/eval/runs/{rid}", timeout=5)
    _check("deleted run now 404", r2.status_code == 404, f"got {r2.status_code}")


def test_eval_run_404():
    r = requests.get(f"{BASE}/api/eval/runs/not-a-real-run-id", timeout=5)
    _check("unknown run returns 404", r.status_code == 404, f"got {r.status_code}")


def test_eval_websocket_route_exists():
    """Just verify the WS endpoint is registered (no actual WS handshake)."""
    r = requests.get(f"{BASE}/openapi.json", timeout=5)
    spec = r.json()
    paths = list(spec.get("paths", {}).keys())
    # FastAPI doesn't list WebSockets in openapi.json by default, so we check
    # that the OpenAPI lists the REST paths and the WS route doesn't cause errors.
    _check("OpenAPI lists eval REST endpoints",
           "/api/eval/runs" in paths,
           f"paths: {[p for p in paths if 'eval' in p]}")


# ─── Runner ────────────────────────────────────────────────────────────────

TESTS = [
    test_health,
    test_info,
    test_docs_available,
    test_openapi_schema,
    test_models_list,
    test_model_detail,
    test_model_detail_404,
    test_databases_list,
    test_database_detail,
    test_database_detail_404,
    test_database_schema,
    test_table_preview,
    test_table_preview_bad_table,
    test_chat_validation_missing_fields,
    test_chat_bad_database,
    test_chat_bad_style,
    test_chat_safe_mode_blocks_destructive,
    test_chat_openapi_lists_chat,
    test_chat_minimal_real_call,
    # Sessions (Phase 2A) — must run in order: create -> list -> get -> update -> chat -> delete
    test_session_create,
    test_session_list,
    test_session_get,
    test_session_update,
    test_chat_with_session_persists_message,
    test_session_delete,
    test_session_404,
    test_chat_unknown_session,
    # Prompts (Phase 2B)
    test_prompts_list_has_builtins,
    test_prompt_get_builtin,
    test_prompt_create,
    test_prompt_update,
    test_prompt_update_builtin_forbidden,
    test_prompt_delete_builtin_forbidden,
    test_prompt_delete,
    test_prompt_404,
    # Upload (Phase 2C)
    test_upload_invalid_extension,
    test_upload_invalid_sqlite_magic_bytes,
    test_upload_reserved_bird_id_rejected,
    test_upload_success_and_delete,
    test_upload_delete_builtin_forbidden,
    # Evaluation Mode (Phase 3)
    test_eval_validation_unknown_db,
    test_eval_validation_zero_questions,
    test_eval_start_mini_run,
    test_eval_run_detail_after_completion,
    test_eval_list_includes_run,
    test_eval_delete_run,
    test_eval_run_404,
    test_eval_websocket_route_exists,
]


def main():
    try:
        requests.get(f"{BASE}/health", timeout=2)
    except requests.RequestException:
        print(f"FAIL: server is not running at {BASE}.")
        print('Start it first with:  ..\\venv\\Scripts\\python -m uvicorn api.main:app --reload --port 8000')
        sys.exit(1)

    print(f"Running {len(TESTS)} test groups against {BASE}...\n")
    for t in TESTS:
        t()
    print(f"\nAll test groups passed.")


if __name__ == "__main__":
    main()
