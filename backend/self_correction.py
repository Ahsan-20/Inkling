"""
Self-correction module: execute generated SQL, retry on error with feedback.

Based on the MAGIC paper (https://arxiv.org/html/2406.12692v1) and RetrySQL
(https://arxiv.org/abs/2507.02529), execution-feedback retry typically adds
+2-4% accuracy by recovering from SQL syntax errors and column hallucinations.

We use max_retries=1 — extra retries rarely help and double latency.
"""
import sqlite3


def execute_check(db_path: str, sql: str, timeout: int = 5) -> str:
    """
    Try to execute the SQL. Returns "" on success, or the error message on failure.
    Read-only — uses BEGIN/ROLLBACK like our evaluator.
    """
    if not sql or not sql.strip():
        return "Empty SQL"
    conn = None
    try:
        conn = sqlite3.connect(db_path, timeout=timeout)
        conn.text_factory = lambda b: b.decode(errors="ignore")
        cursor = conn.cursor()
        conn.execute("BEGIN TRANSACTION;")
        cursor.execute(sql)
        cursor.fetchall()
        conn.rollback()
        return ""
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        return str(e)
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def build_retry_prompt(original_user_msg: str, failed_sql: str, error: str) -> str:
    """
    Construct a retry prompt that gives the model its previous attempt + the error.
    Kept short and direct — RetrySQL-style feedback.
    """
    return f"""{original_user_msg}

Your previous SQL query had an error.

Previous SQL:
```sql
{failed_sql}
```

Error from the database:
{error}

Please carefully review the schema and write a corrected SQL query. Output only the corrected SQL in a ```sql code block."""


def generate_with_self_correction(generate_fn, extract_fn, db_path: str,
                                  system: str, user_msg: str,
                                  max_retries: int = 1):
    """
    Generate SQL with optional self-correction.

    Args:
      generate_fn(system, user) -> str   : function that returns model output text
      extract_fn(text) -> str            : function that extracts SQL from output
      db_path                            : path to SQLite DB for execution check
      system, user_msg                   : initial prompt
      max_retries                        : how many retries on exec error (default 1)

    Returns:
      dict with keys:
        sql           : final SQL (best effort)
        attempts      : list of {sql, error} for each attempt (last one may have no error)
        retried       : bool — was a retry actually triggered?
    """
    # Initial attempt
    response = generate_fn(system, user_msg)
    pred_sql = extract_fn(response)
    error = execute_check(db_path, pred_sql)

    attempts = [{"sql": pred_sql, "error": error}]

    if not error:
        return {"sql": pred_sql, "attempts": attempts, "retried": False}

    # Retry loop — feed the error back to the model
    retried = False
    for attempt_idx in range(max_retries):
        retried = True
        retry_msg = build_retry_prompt(user_msg, pred_sql, error)
        response = generate_fn(system, retry_msg)
        pred_sql = extract_fn(response)
        error = execute_check(db_path, pred_sql)
        attempts.append({"sql": pred_sql, "error": error})
        if not error:
            break  # Fixed — stop retrying

    return {"sql": pred_sql, "attempts": attempts, "retried": retried}
