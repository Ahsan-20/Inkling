"""
Schema linking module.

Approach (RSL-SQL inspired, https://arxiv.org/abs/2411.00073):
  1. Send full schema + question to a small LLM
  2. Ask it to list ONLY the tables and columns needed to answer the question
  3. Parse the JSON output
  4. Filter the schema to those tables/columns
  5. Send the filtered schema to the main model

For correctness, we include PK and FK columns automatically even if the linker
missed them — these are usually needed for JOINs even when the question
doesn't mention them.

When parsing fails or output is malformed, we fall back to the FULL schema
(no filtering) so we never lose information.
"""
import json
import re
import requests
from schema_utils import get_db_info

OLLAMA_URL = "http://localhost:11434/api/chat"


LINK_SYSTEM = (
    "You are a database schema-linking expert. "
    "Given a database schema and a natural-language question, identify ONLY the tables "
    "and columns needed to answer the question. Output strictly valid JSON."
)


LINK_USER_TEMPLATE = """Database Schema:
{schema}

Question:
{question_text}

Identify the tables and columns required to write a SQL query that answers the question.
Include columns used in:
  - The SELECT clause
  - WHERE / HAVING filters
  - JOIN conditions
  - GROUP BY / ORDER BY
  - Any column referenced by the question or hint

Output ONLY a JSON object in exactly this format (no markdown, no explanation):
{{"tables": ["table_a", "table_b"], "columns": {{"table_a": ["col1", "col2"], "table_b": ["col3"]}}}}"""


def call_linker(model: str, system: str, user: str, timeout: int = 180) -> str:
    """
    Single Ollama call for schema linking. We DISABLE thinking via Ollama's
    `think: false` option (the `/no_think` directive in the message is unreliable),
    and use a generous num_predict to allow long JSON outputs.
    """
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        "stream": False,
        "think": False,  # top-level option in newer Ollama versions
        "options": {
            "temperature": 0,
            "num_predict": 2048,
            "num_ctx": 8192,
        },
    }
    resp = requests.post(OLLAMA_URL, json=payload, timeout=timeout)
    resp.raise_for_status()
    return resp.json()["message"]["content"]


def parse_linker_response(response: str) -> dict:
    """Extract the JSON object from the linker's response. Returns {} on failure."""
    # Strip <think>...</think> if model leaks it
    response = re.sub(r"<think>.*?</think>", "", response, flags=re.DOTALL).strip()

    # 1. Try a fenced ```json block first
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", response, re.DOTALL)
    candidate = m.group(1) if m else None

    # 2. Otherwise find the first '{' ... last '}'
    if not candidate:
        start = response.find("{")
        end = response.rfind("}")
        if start >= 0 and end > start:
            candidate = response[start:end + 1]

    if not candidate:
        return {}

    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        # Last-ditch: try to fix common issues (single quotes)
        try:
            return json.loads(candidate.replace("'", '"'))
        except json.JSONDecodeError:
            return {}


def add_pk_fk_columns(db_info: dict, column_filter: dict) -> dict:
    """
    Ensure PK and FK columns are included for every selected table — they're
    nearly always needed for JOINs even when the question doesn't mention them.
    Returns an augmented filter dict.
    """
    if not column_filter:
        return column_filter

    augmented = {t: set(cols) for t, cols in column_filter.items()}

    # Build a lookup: column_idx → (table_name, col_name)
    col_idx_lookup = {}
    for idx, (tbl_idx, col_name) in enumerate(db_info["column_names_original"]):
        if tbl_idx < 0:
            continue
        tbl_name = db_info["table_names_original"][tbl_idx]
        col_idx_lookup[idx] = (tbl_name, col_name)

    # Primary keys
    for pk in db_info.get("primary_keys", []):
        idxs = pk if isinstance(pk, list) else [pk]
        for idx in idxs:
            if idx in col_idx_lookup:
                tbl, col = col_idx_lookup[idx]
                if tbl in augmented:
                    augmented[tbl].add(col)

    # Foreign keys — also add the target side so JOINs work
    for src_idx, tgt_idx in db_info.get("foreign_keys", []):
        for idx in (src_idx, tgt_idx):
            if idx in col_idx_lookup:
                tbl, col = col_idx_lookup[idx]
                if tbl in augmented:
                    augmented[tbl].add(col)

    return augmented


def link_schema(linker_model: str, db_path: str, full_schema: str,
                question: str, evidence: str = "") -> dict:
    """
    Run schema linking on a question. Returns a column_filter dict:
        {table_name: [col1, col2, ...], ...}

    On failure (parse error, missing keys, empty result), returns None
    which signals "use full schema".
    """
    from pathlib import Path

    if evidence and evidence.strip():
        question_text = evidence.strip() + "\n" + question.strip()
    else:
        question_text = question.strip()

    user_msg = LINK_USER_TEMPLATE.format(schema=full_schema, question_text=question_text)

    try:
        response = call_linker(linker_model, LINK_SYSTEM, user_msg)
    except Exception:
        return None

    data = parse_linker_response(response)
    if not data or "tables" not in data or "columns" not in data:
        return None

    tables = data.get("tables", []) or []
    cols   = data.get("columns", {}) or {}

    def clean(s):
        """Strip backticks, double-quotes, and surrounding whitespace from identifiers."""
        return str(s).strip().strip("`").strip('"').strip("[").strip("]").strip()

    # Build {table: set(cols)} with identifier cleanup
    column_filter = {}
    for tbl, col_list in cols.items():
        if isinstance(col_list, list) and col_list:
            cleaned_cols = {clean(c) for c in col_list if clean(c)}
            if cleaned_cols:
                column_filter[clean(tbl)] = cleaned_cols
    # Also include any table from 'tables' even if no cols listed (we'll fill via PK/FK)
    for tbl in tables:
        ct = clean(tbl)
        if ct and ct not in column_filter:
            column_filter[ct] = set()

    if not column_filter:
        return None

    db_id = Path(db_path).stem
    try:
        db_info = get_db_info(db_id)
    except Exception:
        db_info = None

    if db_info is not None:
        # SAFE MODE: trust the linker on which TABLES are needed, but include
        # ALL columns from each selected table. The Q4-linker is unreliable at
        # distinguishing similar-named columns (e.g. `Charter` vs
        # `Charter School (Y/N)`), so column-level filtering causes regressions.
        # Table-level filtering still drops irrelevant tables — the main win.
        all_cols_per_table = {}
        for tbl_idx, col_name in db_info["column_names_original"]:
            if tbl_idx < 0:
                continue
            tbl_name = db_info["table_names_original"][tbl_idx]
            all_cols_per_table.setdefault(tbl_name.lower(), {"orig": tbl_name, "cols": set()})
            all_cols_per_table[tbl_name.lower()]["cols"].add(col_name)

        # For every table the linker mentioned, include all its columns
        expanded = {}
        for tbl in column_filter.keys():
            key = tbl.lower()
            if key in all_cols_per_table:
                entry = all_cols_per_table[key]
                expanded[entry["orig"]] = set(entry["cols"])
        column_filter = expanded

    # Drop tables with no columns (shouldn't happen at this point)
    column_filter = {t: cols for t, cols in column_filter.items() if cols}
    return column_filter if column_filter else None
