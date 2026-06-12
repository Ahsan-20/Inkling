import json
import re
from typing import List, Any, Optional, Iterator
import requests

from api.config import OLLAMA_CHAT_URL, DEFAULT_REQUEST_TIMEOUT_S


_BLOCK_TAGS_RE = re.compile(
    r"<(?:think|action|execute|talk|reflection|step|reasoning|analysis|plan)\b[^>]*>"
    r".*?"
    r"</(?:think|action|execute|talk|reflection|step|reasoning|analysis|plan)>",
    re.DOTALL | re.IGNORECASE,
)
_STRAY_TAG_RE = re.compile(
    r"</?(?:think|action|execute|talk|reflection|step|reasoning|analysis|plan|answer)\b[^>]*>",
    re.IGNORECASE,
)


def _clean_summary(text: str) -> str:
    answer_match = re.search(r"<answer>(.*?)</answer>", text, re.DOTALL | re.IGNORECASE)
    if answer_match:
        text = answer_match.group(1)

    text = _BLOCK_TAGS_RE.sub("", text)
    text = _STRAY_TAG_RE.sub("", text)

    text = re.sub(r"^```[a-z]*\s*", "", text.strip())
    text = re.sub(r"\s*```$", "", text)

    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


_SYSTEM = (
    "You are a helpful data analyst. The user asked a question about a database, "
    "and a SQL query was executed to retrieve relevant data. Your job is to "
    "answer the question in clear natural language based on the result rows.\n\n"
    "Formatting rules:\n"
    "- Be concise and direct. Don't repeat the SQL. Don't apologize or hedge.\n"
    "- Use Markdown formatting:\n"
    "  - Use a numbered or bulleted list when presenting more than 2 items.\n"
    "  - Put each list item on its own line.\n"
    "  - Use **bold** for key numbers or names.\n"
    "  - Separate distinct sections with a blank line.\n"
    "- Never put list items inline (e.g. \"1. A 2. B 3. C\" on one line) — always one per line."
)


def _format_rows_as_table(columns: List[str], rows: List[List[Any]], max_rows: int = 15) -> str:
    if not rows:
        return "(no rows returned)"
    show = rows[:max_rows]
    header = " | ".join(str(c) for c in columns)
    sep = " | ".join("---" for _ in columns)
    body = "\n".join(" | ".join(str(v) if v is not None else "NULL" for v in r) for r in show)
    note = f"\n\n(showing {len(show)} of {len(rows)} rows)" if len(rows) > max_rows else ""
    return f"{header}\n{sep}\n{body}{note}"


_SQL_TUNED_TOKENS = ("arctic", "omnisql", "text2sql", "qwen3-sql")
_FALLBACK_SUMMARY_MODEL = "qwen3:8b"


def _pick_summary_model(chat_model_id: str) -> str:
    lower = chat_model_id.lower()
    if any(tok in lower for tok in _SQL_TUNED_TOKENS):
        return _FALLBACK_SUMMARY_MODEL
    return chat_model_id


def _build_summary_user_msg(question: str, sql: str,
                            columns: List[str], rows: List[List[Any]]) -> str:
    table_repr = _format_rows_as_table(columns, rows)
    return (
        f"User's question:\n{question}\n\n"
        f"SQL that was executed:\n{sql}\n\n"
        f"Result rows:\n{table_repr}\n\n"
        "Write a clear, brief natural-language answer to the user's question."
    )


def summarize(
    question: str,
    sql: str,
    columns: List[str],
    rows: List[List[Any]],
    model_id: str,
    timeout: int = DEFAULT_REQUEST_TIMEOUT_S,
    override_model: Optional[str] = None,
) -> str:
    summary_model = override_model or _pick_summary_model(model_id)
    user_msg = _build_summary_user_msg(question, sql, columns, rows)

    payload = {
        "model": summary_model,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 512},
    }
    resp = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout)
    resp.raise_for_status()
    raw = resp.json()["message"]["content"]
    return _clean_summary(raw)


def summarize_stream(
    question: str,
    sql: str,
    columns: List[str],
    rows: List[List[Any]],
    model_id: str,
    timeout: int = DEFAULT_REQUEST_TIMEOUT_S,
    override_model: Optional[str] = None,
) -> Iterator[str]:
    summary_model = override_model or _pick_summary_model(model_id)
    user_msg = _build_summary_user_msg(question, sql, columns, rows)

    payload = {
        "model": summary_model,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        "stream": True,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 512},
    }
    with requests.post(OLLAMA_CHAT_URL, json=payload, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError:
                continue
            content = chunk.get("message", {}).get("content", "")
            if content:
                yield content
            if chunk.get("done"):
                break


_ERROR_SYSTEM = (
    "You are a SQL tutor. The user asked a question, the system generated SQL, "
    "and that SQL failed when executed against their database. In one short "
    "paragraph (2-3 sentences), explain WHY the SQL failed in plain English a "
    "non-technical user can understand. Suggest what the user could rephrase to fix it. "
    "Don't apologize, don't restate the error verbatim, don't write any SQL."
)


_GENERAL_SYSTEM = (
    "You are Inkling, a local text-to-SQL assistant. The user's current message is "
    "general chat (a greeting, smalltalk, or a question unrelated to their database). "
    "Reply briefly and naturally — one or two sentences is plenty. If they're asking what "
    "you can do, tell them you write SQL queries against the connected database when they "
    "ask data questions. Never invent SQL or pretend you ran a query."
)


def general_chat_stream(
    question: str,
    model_id: str = "qwen3:8b",
    timeout: int = DEFAULT_REQUEST_TIMEOUT_S,
) -> Iterator[str]:
    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": _GENERAL_SYSTEM},
            {"role": "user",   "content": question},
        ],
        "stream": True,
        "think": False,
        "options": {"temperature": 0.5, "num_predict": 300},
    }
    with requests.post(OLLAMA_CHAT_URL, json=payload, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError:
                continue
            content = chunk.get("message", {}).get("content", "")
            if content:
                yield content
            if chunk.get("done"):
                break


def explain_sql_error(
    question: str,
    sql: str,
    error: str,
    schema_ddl: str,
    model_id: str,
    timeout: int = DEFAULT_REQUEST_TIMEOUT_S,
    override_model: Optional[str] = None,
) -> str:
    explain_model = override_model or _pick_summary_model(model_id)

    schema_snippet = schema_ddl[:2000] if schema_ddl else "(schema unavailable)"
    user_msg = (
        f"User's question:\n{question}\n\n"
        f"Generated SQL:\n{sql}\n\n"
        f"SQLite error:\n{error}\n\n"
        f"Database schema (truncated):\n{schema_snippet}\n\n"
        "Explain the failure."
    )

    payload = {
        "model": explain_model,
        "messages": [
            {"role": "system", "content": _ERROR_SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        "stream": False,
        "think": False,
        "options": {"temperature": 0.2, "num_predict": 256},
    }
    resp = requests.post(OLLAMA_CHAT_URL, json=payload, timeout=timeout)
    resp.raise_for_status()
    raw = resp.json()["message"]["content"]
    return _clean_summary(raw)
