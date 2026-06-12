"""
SQL extraction and execution — exact replication of OmniSQL's evaluate_bird.py.

- extract_sql_omnisql() is bit-for-bit identical to OmniSQL's parse_response()
  in train_and_evaluate/infer.py line 7-18.
- extract_sql_raw() handles our finetuned Qwen3 models which output raw SQL.
- execute_sql() and results_match() mirror their execute_sql/compare_sql logic.
- major_vote() mirrors their major_voting() in evaluate_bird.py line 160-195.
"""
import re
import sqlite3
import random
from collections import defaultdict


# ─── SQL extraction ─────────────────────────────────────────────────────────

def extract_sql_omnisql(response: str) -> str:
    """
    EXACT replication of OmniSQL's parse_response() from infer.py:

        pattern = r"```sql\\s*(.*?)\\s*```"
        sql_blocks = re.findall(pattern, response, re.DOTALL)
        if sql_blocks:
            last_sql = sql_blocks[-1].strip()
            return last_sql
        else:
            return ""

    No IGNORECASE flag (theirs is case-sensitive). Takes the LAST block.
    """
    pattern = r"```sql\s*(.*?)\s*```"
    sql_blocks = re.findall(pattern, response, re.DOTALL)
    if sql_blocks:
        return sql_blocks[-1].strip()
    return ""


def extract_sql_raw(response: str) -> str:
    """
    For our finetuned Qwen3 models which output raw SQL (no code block).
    Also strips Qwen3 <think>...</think> reasoning tokens if present.
    """
    response = re.sub(r"<think>.*?</think>", "", response, flags=re.DOTALL).strip()

    # 1. Try sql code block first (some Qwen3 finetunes still use them)
    blocks = re.findall(r"```sql\s*(.*?)\s*```", response, re.DOTALL | re.IGNORECASE)
    if blocks:
        return blocks[-1].strip()

    # 2. Generic ``` ... ``` starting with a SQL keyword
    blocks = re.findall(r"```\s*((?:SELECT|WITH|INSERT|UPDATE|DELETE).*?)\s*```",
                        response, re.DOTALL | re.IGNORECASE)
    if blocks:
        return blocks[-1].strip()

    # 3. Raw SQL — pattern starts with SELECT or WITH
    match = re.search(r"^(SELECT|WITH)\s+.+", response,
                      re.DOTALL | re.IGNORECASE | re.MULTILINE)
    if match:
        return response.strip()

    # 4. SQL: prefix (few-shot style)
    match = re.search(r"SQL:\s*((?:SELECT|WITH).+)", response, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()

    return ""


# ─── SQL execution ──────────────────────────────────────────────────────────

def execute_sql(db_path: str, sql: str, timeout: int = 10):
    """
    Mirrors OmniSQL's execute_sql() in evaluate_bird.py:
      - BEGIN TRANSACTION + ROLLBACK (safe, read-only)
      - Returns frozenset of rows on success, None on any error
    """
    if not sql or not sql.strip():
        return None
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        conn.text_factory = lambda b: b.decode(errors="ignore")
        cursor = conn.cursor()
        conn.execute("BEGIN TRANSACTION;")
        cursor.execute(sql)
        result = frozenset(cursor.fetchall())
        conn.rollback()
        return result
    except Exception:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        return None
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def results_match(pred_result, gold_result) -> bool:
    """Mirrors compare_sql: set(predicted_res) == set(ground_truth_res)."""
    if pred_result is None or gold_result is None:
        return False
    return pred_result == gold_result


# ─── Major voting ───────────────────────────────────────────────────────────

def major_vote(db_path: str, pred_sqls: list,
               return_random_when_all_errors: bool = True) -> str:
    """
    EXACT replication of OmniSQL's major_voting() in evaluate_bird.py line 160-195.

    Algorithm:
      1. Execute each predicted SQL, group by execution result (frozenset of rows)
      2. Pick the SQL whose result group has the most votes
      3. If ALL predicted SQLs are invalid, pick a random one (or "Error SQL")
    """
    if not pred_sqls:
        return ""

    execution_results = []
    for sql in pred_sqls:
        result = execute_sql(db_path, sql)
        execution_results.append({
            "sql": sql,
            "query_result": result,
            "valid": 1 if result is not None else 0,
        })

    # All invalid → random one (matches their return_random_one_when_all_errors)
    if sum(r["valid"] for r in execution_results) == 0:
        if return_random_when_all_errors:
            return random.choice(execution_results)["sql"]
        return "Error SQL"

    # Count votes per execution result
    vote_counts = {}
    for r in execution_results:
        if r["valid"] == 1:
            key = r["query_result"]
            if key in vote_counts:
                vote_counts[key]["votes"] += 1
            else:
                vote_counts[key] = {"votes": 1, "sql": r["sql"]}

    # Pick the SQL whose result has the most votes
    best = max(vote_counts.values(), key=lambda x: x["votes"])
    return best["sql"]
