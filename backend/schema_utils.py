"""
Schema builder — EXACT replication of OmniSQL's process_dataset.py::obtain_db_details
for the BIRD inference case (mode='dev', source='bird').

Uses BIRD's dev_tables.json (not SQLite PRAGMA) for db_info — this is what
the model was trained to see. Includes column descriptions, abstract types,
and 2 sampled values per column (value_limit_num=2 per their process_dataset.sh).
"""
import json
import sqlite3
import re
from pathlib import Path
from collections import OrderedDict

DEV_TABLES_JSON = Path(r"E:\fiverr\uni project\dev\dev_20240627\dev_tables.json")
VALUE_LIMIT_NUM = 2  # from process_dataset.sh line 10: --value_limit_num 2

# SQL_RESERVED + helpers copied verbatim from process_dataset.py
SQL_RESERVED = {
    'IDENTIFIED','FOREIGN','CONSTRAINT','USER','POSITION','DESCRIBE','CHECK','RECURSIVE',
    'REAL','CONTINUE','GLOBAL','RLIKE','INSENSITIVE','BOOLEAN','CHAR','ROLE','CASE',
    'SCHEMA','CLOB','RESIGNAL','ROW','DEC','TOP','EXCEPT','SENSITIVE','OUT','RENAME',
    'READS','BLOB','INT','EXTERNAL','LOCALTIMESTAMP','DECLARE','DO','AS','OVER',
    'CONDITION','SELECT','SAVEPOINT','WITHIN','ELSEIF','UNLOCK','DATABASE','TRIGGER',
    'ACCESS','FALSE','BREAK','ITERATE','SMALLINT','ASC','YEAR','DELETE','ROLLBACK','ON',
    'ESCAPE','CREATE','MONTH','SPECIFIC','SESSION','SQLSTATE','HOLD','SET','EXPLAIN',
    'RETURN','ROWNUM','BINARY','SYSDATE','SQLWARNING','EXTEND','CAST','FOR','TERMINATED',
    'VIEW','TRAILING','HOUR','VARYING','RESTRICT','RIGHT','DISTINCT','JOIN','UNKNOWN',
    'VALUES','TABLE','OR','DOUBLE','DROP','COMMIT','PRECISION','LANGUAGE','START',
    'INTERSECT','IGNORE','NULL','CURRENT_DATE','LOCK','INTO','NEW','DESC','STATIC',
    'MODIFIES','GRANT','VALUE','LIMIT','MODULE','DATE','LOCALTIME','PERCENT','REPEAT',
    'FULL','USAGE','ORDER','WHEN','PRIMARY','BETWEEN','CURSOR','DECIMAL','HAVING','IF',
    'FILTER','INDEX','ILIKE','VARCHAR','EXEC','USING','ROWS','PLACING','WHILE','EXECUTE',
    'EACH','LEFT','FLOAT','COLLATE','CURRENT_TIME','OPEN','RANGE','CROSS','FUNCTION',
    'TIME','BOTH','NOT','CONVERT','NCHAR','KEY','DEFAULT','LIKE','ANALYZE','EXISTS','IN',
    'BIT','INOUT','SUM','NUMERIC','AFTER','LEAVE','INSERT','TO','COUNT','THEN','BEFORE',
    'OUTER','COLUMN','ONLY','END','PROCEDURE','OFFSET','ADD','INNER','RELEASE','FROM',
    'DAY','NO','CALL','BY','LOCAL','ZONE','TRUE','EXIT','LEADING','INTEGER','MERGE','OLD',
    'AVG','MIN','SQL','LOOP','SIGNAL','REFERENCES','MINUTE','UNIQUE','GENERATED','ALL',
    'MATCH','CASCADE','UNION','COMMENT','FETCH','UNDO','UPDATE','WHERE','ELSE','PARTITION',
    'BIGINT','CHARACTER','CURRENT_TIMESTAMP','ALTER','INTERVAL','REVOKE','CONNECT','WITH',
    'TIMESTAMP','GROUP','BEGIN','CURRENT','REGEXP','NATURAL','SOME','SQLEXCEPTION','MAX',
    'SUBSTRING','OF','AND','REPLACE','IS'
}
SPECIAL_CHARS_PATTERN = re.compile(r'[^a-zA-Z0-9_]')


def needs_backticks(identifier):
    """From process_dataset.py line 50-55."""
    if identifier.upper() in SQL_RESERVED:
        return True
    if SPECIAL_CHARS_PATTERN.search(identifier):
        return True
    return False


def format_identifier(identifier):
    """From process_dataset.py line 57-60."""
    if needs_backticks(identifier):
        return f'`{identifier}`'
    return identifier


# ─── Load tables.json once ───────────────────────────────────────────────────

_db_info_cache = None


def get_db_info(db_id: str) -> dict:
    """Look up a database's info from BIRD's dev_tables.json."""
    global _db_info_cache
    if _db_info_cache is None:
        with open(DEV_TABLES_JSON, encoding="utf-8") as f:
            tables = json.load(f)
        _db_info_cache = {t["db_id"]: t for t in tables}
    if db_id not in _db_info_cache:
        raise KeyError(f"db_id '{db_id}' not in dev_tables.json")
    return _db_info_cache[db_id]


# ─── Sample column values (exact replica of sample_table_values) ─────────────

def sample_table_values(db_file_dir: str, table_names: list, limit_num: int) -> dict:
    """EXACT replica of process_dataset.py::sample_table_values (line 62-99)."""
    db_values_dict = dict()

    conn = sqlite3.connect(db_file_dir)
    conn.text_factory = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else b
    cursor = conn.cursor()

    for table_name in table_names:
        try:
            cursor.execute(f"PRAGMA table_info(`{table_name}`);")
            columns = cursor.fetchall()
            column_names = [column[1] for column in columns]
        except Exception:
            continue

        for column_name in column_names:
            try:
                query = f"""
                SELECT `{column_name}`
                FROM (
                    SELECT DISTINCT `{column_name}`
                    FROM `{table_name}`
                    WHERE `{column_name}` IS NOT NULL and `{column_name}` != ''
                ) AS unique_values
                LIMIT {limit_num};
                """
                cursor.execute(query)
                values = cursor.fetchall()
                values = [value[0] for value in values]
                for idx in range(len(values)):
                    if isinstance(values[idx], str):
                        values[idx] = values[idx][:40]
                if len(values) > 0:
                    db_values_dict[f"{table_name}.{column_name}".lower()] = values
            except Exception:
                pass

    cursor.close()
    conn.close()
    return db_values_dict


# ─── Question-relevant value retrieval (substring approx of their Lucene BM25) ─

def _obtain_n_grams(text: str, max_n: int = 8):
    """Approximation of obtain_n_grams (process_dataset.py line 153)."""
    tokens = re.findall(r"\w+", text.lower())
    all_grams = []
    for n in range(1, max_n + 1):
        for i in range(len(tokens) - n + 1):
            all_grams.append(" ".join(tokens[i:i+n]))
    return all_grams


_STOPWORDS = {
    'the','a','an','of','in','on','at','for','to','from','by','with','as','is','are',
    'was','were','be','been','being','and','or','but','not','no','if','then','this','that',
    'these','those','what','which','who','when','where','why','how','all','any','each',
    'most','other','some','such','can','will','do','does','please','list','find','give',
    'tell','show','many','much','than','more','less','most','least','top','first','last',
    'between','about','among','only','also','too','very','here','there'
}


def _longest_substring_in(value: str, target: str) -> int:
    """
    Return the length of the longest substring of `value` that appears in `target`.
    Both lowercased. Used to score how well a DB value matches the question.
    """
    v, t = value.lower(), target.lower()
    n = len(v)
    if n == 0:
        return 0
    best = 0
    # Iterate over substrings of v, longest first, return immediately on first match
    for length in range(n, 0, -1):
        if length <= best:
            break
        for i in range(0, n - length + 1):
            if v[i:i + length] in t:
                return length
    return best


def get_question_relevant_values(question: str, sampled_values: dict,
                                 db_path: str = None,
                                 score_threshold: float = 0.85) -> dict:
    """
    Find DB values matching the question, using OmniSQL's substring-match-ratio
    threshold (process_dataset.py line 132): a value is "relevant" if the longest
    matching substring covers >= 85% of the value's length.

    This matches "Continuation School" against "in continuation schools" (ratio 1.0)
    but correctly rejects "Eureka City Schools" against "schools in Alameda County"
    (ratio 7/19 = 0.37).

    Two passes:
      1. Score sampled values (cheap, in-memory)
      2. (if db_path) LIKE-query each text column for question keywords,
         then score the returned values
    """
    if not question:
        return {}

    relevant = {}

    def consider(key: str, value):
        if not isinstance(value, str):
            return
        v = value.strip()
        if len(v) < 3 or len(v) > 60:
            return
        match_len = _longest_substring_in(v, question)
        if match_len / len(v) >= score_threshold:
            relevant.setdefault(key, [])
            if v not in relevant[key]:
                relevant[key].append(v)

    # Pass 1: score every sampled value
    for key, vals in sampled_values.items():
        for v in vals:
            consider(key, v)

    # Pass 2: direct DB candidate retrieval
    if db_path:
        # Get single keywords (excluding stopwords/short tokens) — used as LIKE
        # patterns to find candidate values; scoring is done by consider().
        words = re.findall(r"\w+", question.lower())
        keywords = [w for w in words if len(w) >= 4 and w not in _STOPWORDS and not w.isdigit()]
        keywords = list(dict.fromkeys(keywords))[:15]  # cap to keep query count bounded
        if not keywords:
            return relevant

        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
            conn.text_factory = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else b
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'")
            tables = [r[0] for r in cur.fetchall()]

            for table in tables:
                cur.execute(f"PRAGMA table_info(`{table}`)")
                cols = [(r[1], (r[2] or "").upper()) for r in cur.fetchall()]
                for col_name, col_type in cols:
                    if "INT" in col_type or "REAL" in col_type or "FLOAT" in col_type or "DATE" in col_type:
                        continue
                    key = f"{table}.{col_name}".lower()
                    for term in keywords:
                        try:
                            cur.execute(
                                f'SELECT DISTINCT "{col_name}" FROM "{table}" '
                                f'WHERE LOWER("{col_name}") LIKE ? LIMIT 5',
                                (f"%{term}%",),
                            )
                            for row in cur.fetchall():
                                consider(key, row[0])
                        except Exception:
                            pass
            conn.close()
        except Exception:
            pass

    return relevant


# ─── obtain_db_details — EXACT port of process_dataset.py line 221-352 ────────

def obtain_db_details(db_info: dict, data_source: str,
                      sampled_db_values_dict: dict, relavant_db_values_dict: dict,
                      output_seq: str, mode: str, question: str,
                      column_filter: dict = None) -> str:
    """
    Bit-for-bit port of process_dataset.py::obtain_db_details for mode != 'train'.
    For BIRD inference: data_source='bird', mode='dev'.

    Optional column_filter: {table_name: set(col_name, col_name, ...)} — only these
    columns are included in the output. Tables not in the filter dict are excluded
    entirely. Used by schema linking to narrow the prompt.
    """
    db_details = []
    assert len(db_info["column_names_original"]) == \
           len(db_info["column_names"]) == \
           len(db_info["column_types"])

    # mode != 'train': put all tables and columns in the prompt (line 256-258)
    if column_filter is None:
        used_column_idx_list = list(range(len(db_info["column_names_original"])))
    else:
        # Build idx list from the filter
        used_column_idx_list = []
        # Lowercase the filter for case-insensitive matching
        filt = {t.lower(): {c.lower() for c in cols} for t, cols in column_filter.items()}
        for idx, (tbl_idx, col_name) in enumerate(db_info["column_names_original"]):
            if tbl_idx < 0:
                continue
            tbl_name = db_info["table_names_original"][tbl_idx].lower()
            if tbl_name in filt and col_name.lower() in filt[tbl_name]:
                used_column_idx_list.append(idx)

    for outer_table_idx, table_name in enumerate(db_info["table_names_original"]):
        column_info_list = []
        pk_columns = []
        fk_info = []

        for column_idx, ((inner_table_idx, column_name),
                         (_, column_comment),
                         column_type) in enumerate(zip(
            db_info["column_names_original"],
            db_info["column_names"],
            db_info["column_types"]
        )):
            if inner_table_idx == outer_table_idx:
                if column_idx not in used_column_idx_list:
                    continue

                column_values = []
                key = f"{table_name}.{column_name}".lower()
                if key in relavant_db_values_dict:
                    column_values.extend(relavant_db_values_dict[key])
                if key in sampled_db_values_dict:
                    column_values.extend(sampled_db_values_dict[key])
                column_values = list(dict.fromkeys(column_values))
                column_values = column_values[:6]

                # For non-synthetic source (BIRD goes here):
                # process_dataset.py line 293-301
                if column_name.lower() in [
                    column_comment.lower(),
                    column_comment.lower().replace(" ", "_"),
                    column_comment.lower().replace(" ", "")
                ] or column_comment.strip() == "":
                    column_info = f'    {format_identifier(column_name)} {column_type},'
                    if len(column_values) > 0:
                        column_info += f" -- example: {column_values}"
                else:
                    column_info = f'    {format_identifier(column_name)} {column_type}, -- {column_comment}'
                    if len(column_values) > 0:
                        column_info += f", example: {column_values}"

                column_info_list.append(column_info)

                # Primary keys (line 305-311)
                for primary_keys_idx in db_info["primary_keys"]:
                    if isinstance(primary_keys_idx, int):
                        if column_idx == primary_keys_idx:
                            pk_columns.append(column_name)
                    elif isinstance(primary_keys_idx, list):
                        if column_idx in primary_keys_idx:
                            pk_columns.append(column_name)

                # Foreign keys (line 313-321)
                for (source_column_idx, target_column_idx) in db_info["foreign_keys"]:
                    if column_idx == source_column_idx:
                        s_table_idx = db_info["column_names_original"][source_column_idx][0]
                        s_table_name = db_info["table_names_original"][s_table_idx]
                        s_col_name = db_info["column_names_original"][source_column_idx][1]
                        t_table_idx = db_info["column_names_original"][target_column_idx][0]
                        t_table_name = db_info["table_names_original"][t_table_idx]
                        t_col_name = db_info["column_names_original"][target_column_idx][1]
                        fk_info.append(
                            f'    CONSTRAINT fk_{s_table_name.lower().replace(" ", "_")}_{s_col_name.lower().replace(" ", "_")} '
                            f'FOREIGN KEY ({format_identifier(s_col_name)}) '
                            f'REFERENCES {format_identifier(t_table_name)} ({format_identifier(t_col_name)}),'
                        )

        # Assemble the CREATE TABLE block (line 323-338)
        if len(column_info_list) > 0:
            pk_columns = list(OrderedDict.fromkeys(pk_columns))
            if len(pk_columns) > 0:
                pk_info = ['    PRIMARY KEY (' +
                           ', '.join([f'{format_identifier(c)}' for c in pk_columns]) + '),']
            else:
                pk_info = []
            fk_info = list(OrderedDict.fromkeys(fk_info))

            table_ddl = f'CREATE TABLE {format_identifier(table_name)} (\n'
            table_ddl += "\n".join(column_info_list + pk_info + fk_info)
            if table_ddl.endswith(","):
                table_ddl = table_ddl[:-1]
            table_ddl += "\n);"
            db_details.append(table_ddl)

    return "\n\n".join(db_details)


# ─── Public API ──────────────────────────────────────────────────────────────

def get_schema_for_omnisql(db_path: str, question: str = "",
                           column_filter: dict = None) -> str:
    """
    Builds OmniSQL schema using BIRD's dev_tables.json — exactly as their pipeline does.
    Optional column_filter narrows the output to the specified tables/columns.
    """
    db_id = Path(db_path).stem
    db_info = get_db_info(db_id)

    sampled = sample_table_values(db_path, db_info["table_names_original"], VALUE_LIMIT_NUM)
    relevant = get_question_relevant_values(question, sampled, db_path=db_path)

    return obtain_db_details(
        db_info=db_info,
        data_source="bird",
        sampled_db_values_dict=sampled,
        relavant_db_values_dict=relevant,
        output_seq="",
        mode="dev",
        question=question,
        column_filter=column_filter,
    )


def get_schema_for_qwen3_finetuned(db_path: str) -> str:
    """
    EXACT replication of the schema_cache format from fine-tune-qwen3.ipynb Cell 10.
    Your model was trained on this specific format.

    Format per table:
        CREATE TABLE table_name (
          col1 type[ PRIMARY KEY],
          col2 type,
          ...
        );

    Notes (matching the training notebook):
      - 2-space indent before columns (NOT 4-space)
      - No backticks on any identifiers
      - Abstract types from tables.json (text/integer/real/date), NOT SQLite types
      - PRIMARY KEY appended inline on the column line
      - Composite PKs (nested lists in primary_keys) are NOT marked
        (matches the `j in db.get('primary_keys', [])` check in the notebook)
      - NO foreign-key constraints
      - NO column comments or example values
      - Tables joined with single newline (NOT blank line)
    """
    db_id = Path(db_path).stem
    db_info = get_db_info(db_id)

    ddl_statements = []
    for i, table_name in enumerate(db_info["table_names_original"]):
        cols = []
        for j, (table_idx, col_name) in enumerate(db_info["column_names_original"]):
            if table_idx == i:
                col_type = db_info["column_types"][j] if j < len(db_info["column_types"]) else "TEXT"
                pk = " PRIMARY KEY" if j in db_info.get("primary_keys", []) else ""
                cols.append(f"  {col_name} {col_type}{pk}")

        ddl = f"CREATE TABLE {table_name} (\n" + ",\n".join(cols) + "\n);"
        ddl_statements.append(ddl)

    return "\n".join(ddl_statements)


def get_schema_ddl(db_path: str) -> str:
    """Backward-compat alias — routes to the finetuned-Qwen3 format."""
    return get_schema_for_qwen3_finetuned(db_path)
