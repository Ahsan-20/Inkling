import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from api.config import PREPROCESSED_DIR

DEFAULT_SAMPLES_PER_COLUMN = 5
MAX_VALUE_CHARS = 80


class PreprocessError(Exception):
    pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def metadata_path(db_id: str) -> Path:
    return PREPROCESSED_DIR / f"{db_id}.json"


def load_metadata(db_id: str) -> Optional[Dict[str, Any]]:
    p = metadata_path(db_id)
    if not p.exists():
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_metadata(db_id: str, payload: Dict[str, Any]) -> Path:
    p = metadata_path(db_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    return p


def _safe_ident(name: str) -> str:
    return name.replace('"', '""')


def _read_schema(cur: sqlite3.Cursor) -> Dict[str, List[Tuple[int, str, str, int, Any, int]]]:
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )
    tables = [r[0] for r in cur.fetchall()]
    schema: Dict[str, List[Tuple[int, str, str, int, Any, int]]] = {}
    for t in tables:
        cur.execute(f'PRAGMA table_info("{_safe_ident(t)}")')
        schema[t] = cur.fetchall()
    return schema


def _read_declared_fks(cur: sqlite3.Cursor, table: str) -> List[Dict[str, str]]:
    cur.execute(f'PRAGMA foreign_key_list("{_safe_ident(table)}")')
    out = []
    for row in cur.fetchall():
        # row: (id, seq, table, from, to, on_update, on_delete, match)
        out.append({
            "from_table": table,
            "from_column": row[3],
            "to_table": row[2],
            "to_column": row[4] or row[3],
            "source": "declared",
        })
    return out


def _infer_fks(schema: Dict[str, List[Any]]) -> List[Dict[str, str]]:
    pk_index: Dict[str, Tuple[str, str]] = {}
    for table, cols in schema.items():
        for _cid, name, _ctype, _nn, _dflt, pk in cols:
            if pk:
                key = name.lower()
                pk_index.setdefault(key, (table, name))

    inferred: List[Dict[str, str]] = []
    for table, cols in schema.items():
        for _cid, name, _ctype, _nn, _dflt, pk in cols:
            if pk:
                continue
            lname = name.lower()
            candidates: List[Tuple[str, str]] = []
            if lname in pk_index and pk_index[lname][0] != table:
                candidates.append(pk_index[lname])
            if lname.endswith("_id") and lname[:-3] in pk_index and pk_index[lname[:-3]][0] != table:
                candidates.append(pk_index[lname[:-3]])
            if not candidates and lname.endswith("id") and lname not in ("id",):
                stem = lname[:-2].rstrip("_")
                for k, v in pk_index.items():
                    if v[0] != table and (k == stem or v[0].lower().startswith(stem)):
                        candidates.append(v)
                        break
            if candidates:
                to_table, to_col = candidates[0]
                inferred.append({
                    "from_table": table,
                    "from_column": name,
                    "to_table": to_table,
                    "to_column": to_col,
                    "source": "inferred",
                })
    return inferred


def _sample_values(
    cur: sqlite3.Cursor,
    table: str,
    column: str,
    n: int = DEFAULT_SAMPLES_PER_COLUMN,
) -> List[str]:
    try:
        cur.execute(
            f'SELECT DISTINCT "{_safe_ident(column)}" '
            f'FROM "{_safe_ident(table)}" '
            f'WHERE "{_safe_ident(column)}" IS NOT NULL '
            f'LIMIT ?',
            (n,),
        )
        out: List[str] = []
        for row in cur.fetchall():
            v = row[0]
            if v is None:
                continue
            s = str(v).strip()
            if not s:
                continue
            if len(s) > MAX_VALUE_CHARS:
                s = s[:MAX_VALUE_CHARS] + "…"
            out.append(s)
        return out
    except sqlite3.Error:
        return []


def preprocess_database(
    db_id: str,
    db_path: Path,
    samples_per_column: int = DEFAULT_SAMPLES_PER_COLUMN,
) -> Dict[str, Any]:
    if not db_path.exists():
        raise PreprocessError(f"Database file not found: {db_path}")

    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        conn.text_factory = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else b
        cur = conn.cursor()
    except sqlite3.Error as e:
        raise PreprocessError(f"Couldn't open database: {e}")

    try:
        schema = _read_schema(cur)
        if not schema:
            raise PreprocessError("Database has no user tables.")

        tables_out: List[Dict[str, Any]] = []
        example_values: Dict[str, List[str]] = {}
        fks: List[Dict[str, str]] = []

        for table, cols in schema.items():
            fks.extend(_read_declared_fks(cur, table))

            col_list = []
            for _cid, name, ctype, notnull, dflt, pk in cols:
                col_list.append({
                    "name": name,
                    "type": (ctype or "TEXT").upper(),
                    "primary_key": bool(pk),
                    "not_null": bool(notnull),
                    "default": dflt,
                })
                samples = _sample_values(cur, table, name, samples_per_column)
                if samples:
                    example_values[f"{table}.{name}"] = samples

            try:
                cur.execute(f'SELECT COUNT(*) FROM "{_safe_ident(table)}"')
                row_count = cur.fetchone()[0]
            except sqlite3.Error:
                row_count = None

            tables_out.append({
                "name": table,
                "columns": col_list,
                "row_count": row_count,
            })

        declared_keys = {(f["from_table"], f["from_column"], f["to_table"], f["to_column"])
                        for f in fks}
        for f in _infer_fks(schema):
            key = (f["from_table"], f["from_column"], f["to_table"], f["to_column"])
            if key not in declared_keys:
                fks.append(f)

        payload = {
            "db_id": db_id,
            "preprocessed_at": _now_iso(),
            "tables": tables_out,
            "example_values": example_values,
            "foreign_keys": fks,
        }
        save_metadata(db_id, payload)
        return payload
    finally:
        conn.close()


def build_user_schema_prompt(db_path: Path, metadata: Dict[str, Any]) -> str:
    parts: List[str] = []
    fk_by_table: Dict[str, List[Dict[str, str]]] = {}
    for f in metadata.get("foreign_keys", []):
        fk_by_table.setdefault(f["from_table"], []).append(f)

    for tbl in metadata.get("tables", []):
        name = tbl["name"]
        col_defs: List[str] = []
        pks: List[str] = []
        for c in tbl["columns"]:
            line = f'  "{c["name"]}" {c["type"]}'
            if c["primary_key"]:
                line += " PRIMARY KEY"
                pks.append(c["name"])
            if c.get("not_null"):
                line += " NOT NULL"
            col_defs.append(line)

        for fk in fk_by_table.get(name, []):
            tag = " -- inferred" if fk.get("source") == "inferred" else ""
            col_defs.append(
                f'  FOREIGN KEY ("{fk["from_column"]}") '
                f'REFERENCES "{fk["to_table"]}"("{fk["to_column"]}"){tag}'
            )

        create = f'CREATE TABLE "{name}" (\n' + ",\n".join(col_defs) + "\n);"
        parts.append(create)

        sample_lines: List[str] = []
        for c in tbl["columns"]:
            key = f'{name}.{c["name"]}'
            vals = metadata.get("example_values", {}).get(key, [])
            if vals:
                vals_display = ", ".join(v for v in vals[:3])
                sample_lines.append(f'  {c["name"]}: {vals_display}')
        if sample_lines:
            parts.append(f"-- Example values from {name}:\n" + "\n".join(sample_lines))

    return "\n\n".join(parts)
