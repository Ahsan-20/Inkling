"""
SQL repair module — post-processing fixes for common Arctic-R1 errors.

Two functions:
  1. repair_sql_schema(sql, db_path):
     Detects `alias.column` references where the column actually lives in
     a DIFFERENT table, and rewrites to use the correct alias. Catches the
     "FROM schools frpm" alias-confusion pattern we saw.

  2. add_backticks(sql, db_path):
     Adds backticks around column names with special characters (spaces, parens,
     hyphens, slashes) that the model forgot to quote. Catches the
     "Enrollment ('K-12')" → `Enrollment (K-12)` pattern.

Both are zero-LLM-cost post-processing. Run before execute_sql.
"""
import re
import sqlite3

# SQL keywords we should never treat as identifiers
SQL_KEYWORDS = {
    "SELECT","FROM","WHERE","AND","OR","NOT","IN","IS","NULL","AS","ON","BY",
    "JOIN","INNER","OUTER","LEFT","RIGHT","FULL","CROSS","UNION","INTERSECT",
    "EXCEPT","GROUP","ORDER","HAVING","LIMIT","OFFSET","DISTINCT","ALL","CASE",
    "WHEN","THEN","ELSE","END","COUNT","SUM","AVG","MIN","MAX","CAST","WITH",
    "DESC","ASC","BETWEEN","LIKE","INTO","INSERT","UPDATE","DELETE","CREATE",
    "DROP","TABLE","INDEX","VIEW","TRIGGER","IF","EXISTS",
}


def _get_db_columns(db_path: str) -> dict:
    """Return {table_name (lower): {col_name: original_col_name}}."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'")
    tables = [r[0] for r in cur.fetchall()]
    out = {}
    for t in tables:
        cur.execute(f"PRAGMA table_info(`{t}`)")
        out[t.lower()] = {r[1].lower(): r[1] for r in cur.fetchall()}
    conn.close()
    return out


def _extract_aliases(sql: str) -> dict:
    """
    Build {alias_lower: actual_table_original_case} from FROM/JOIN clauses.
    Handles:  FROM tbl, FROM tbl AS a, FROM tbl a, JOIN tbl b
    """
    aliases = {}
    # 1. table AS alias
    for m in re.finditer(r"(?:FROM|JOIN)\s+`?(\w+)`?\s+AS\s+`?(\w+)`?", sql, re.IGNORECASE):
        tbl, alias = m.group(1), m.group(2)
        aliases[alias.lower()] = tbl
    # 2. table alias (no AS)
    for m in re.finditer(r"(?:FROM|JOIN)\s+`?(\w+)`?\s+`?(\w+)`?(?=\s|$|;|\)|,|\b(?:ON|WHERE|INNER|LEFT|RIGHT|FULL|JOIN|GROUP|ORDER)\b)",
                         sql, re.IGNORECASE):
        tbl, alias = m.group(1), m.group(2)
        if alias.upper() in SQL_KEYWORDS:
            continue
        aliases[alias.lower()] = tbl
    # 3. Bare table (no alias — table acts as its own alias)
    for m in re.finditer(r"(?:FROM|JOIN)\s+`?(\w+)`?(?=\s|$|;|\))", sql, re.IGNORECASE):
        tbl = m.group(1)
        aliases.setdefault(tbl.lower(), tbl)
    return aliases


def repair_sql_schema(sql: str, db_path: str) -> str:
    """
    Find `alias.column` references where the column doesn't exist in the
    aliased table — but DOES exist in another table referenced in the same
    FROM/JOIN. Rewrite to use the correct alias.

    Example: query says `T1.MailStreet` but T1 is frpm (doesn't have MailStreet)
    and schools (aliased as T2) has it. We rewrite to T2.MailStreet.
    """
    if not sql or not sql.strip():
        return sql

    try:
        tables_cols = _get_db_columns(db_path)
        aliases = _extract_aliases(sql)
    except Exception:
        return sql

    if not aliases:
        return sql

    # Build reverse map: column (lower) -> set of (table_lower) where it appears
    col_to_tables = {}
    for tbl_lower, cols in tables_cols.items():
        for col_lower in cols.keys():
            col_to_tables.setdefault(col_lower, set()).add(tbl_lower)

    # Match `?alias?.`?column?` — handles backticked and unbacked
    pattern = re.compile(
        r"(`?)(\w+)\1\s*\.\s*(`?)([\w \-/()%]+?)\3(?=[\s,)=<>+\-*/]|\Z|$)",
        re.UNICODE,
    )

    def replace_ref(m):
        alias = m.group(2)
        col = m.group(4).strip()
        if not alias or not col:
            return m.group(0)
        alias_lower = alias.lower()
        col_lower = col.lower()

        actual_table = aliases.get(alias_lower)
        if not actual_table:
            return m.group(0)
        actual_table_lower = actual_table.lower()

        # If alias's table has this column, all is fine
        if col_lower in tables_cols.get(actual_table_lower, {}):
            return m.group(0)

        # The column is missing from this table. Where does it live?
        candidate_tables = col_to_tables.get(col_lower, set())
        if not candidate_tables:
            return m.group(0)  # column doesn't exist anywhere — model error we can't fix

        # Find an alias that maps to one of the candidate tables
        for cand_alias_lower, cand_tbl in aliases.items():
            if cand_tbl.lower() in candidate_tables and cand_alias_lower != alias_lower:
                # Repair: replace the alias with the correct one
                orig_col_name = tables_cols[cand_tbl.lower()][col_lower]
                col_token = f"`{orig_col_name}`" if any(c in orig_col_name for c in " ()-/%") else orig_col_name
                # SQLite identifiers are case-insensitive, so lowered alias works
                return f"{cand_alias_lower}.{col_token}"
        return m.group(0)

    return pattern.sub(replace_ref, sql)


def add_missing_backticks(sql: str, db_path: str) -> str:
    """
    Find unquoted column names that need backticks (have spaces, parens, etc.)
    Only repairs cases where SQL fails to execute and we can pinpoint the culprit.
    Conservative — only adds backticks around exact column names that exist.
    """
    if not sql:
        return sql
    try:
        tables_cols = _get_db_columns(db_path)
    except Exception:
        return sql

    # Collect all column names that NEED backticks (contain space or paren or hyphen)
    needs_backtick_cols = set()
    for cols in tables_cols.values():
        for orig in cols.values():
            if any(c in orig for c in " ()-/%"):
                needs_backtick_cols.add(orig)

    # Process per-line and skip the contents of string literals — substituting
    # backticks inside `'some string'` would corrupt the literal.
    repaired_lines = []
    for line in sql.splitlines():
        # Split the line into alternating "outside" and "inside-quotes" segments
        segments = re.split(r"('(?:[^']|'')*')", line)
        for i, seg in enumerate(segments):
            # Even indices are OUTSIDE quotes; odd indices are quoted strings
            if i % 2 == 1:
                continue
            for col_name in needs_backtick_cols:
                backticked = f"`{col_name}`"
                if backticked in seg:
                    continue  # already quoted in this segment
                escaped = re.escape(col_name)
                # Negative lookbehind: not preceded by backtick, word char, or quote
                # Negative lookahead: not followed by word char or quote
                pattern = re.compile(rf"(?<![`\w'\"]){escaped}(?![\w'\"])")
                seg = pattern.sub(backticked, seg)
            segments[i] = seg
        repaired_lines.append("".join(segments))
    return "\n".join(repaired_lines)


def repair_sql(sql: str, db_path: str) -> str:
    """Apply all repairs in sequence."""
    sql = add_missing_backticks(sql, db_path)
    sql = repair_sql_schema(sql, db_path)
    return sql
