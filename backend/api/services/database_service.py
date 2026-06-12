import sys
import sqlite3
from pathlib import Path
from typing import List, Optional

from api.config import BIRD_DB_ROOT, USER_DATABASES_DIR, MAX_RESULT_ROWS
from api.schemas.database import (
    DatabaseSummary, DatabaseDetailResponse, DatabaseSchemaResponse,
    TableSchema, ColumnInfo, ForeignKeyRef, TablePreviewResponse,
)

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from schema_utils import get_db_info  # noqa: E402


class DatabaseNotFound(Exception):
    pass


class TableNotFound(Exception):
    pass


def _bird_database_paths() -> List[Path]:
    if not BIRD_DB_ROOT.exists():
        return []
    out = []
    for entry in sorted(BIRD_DB_ROOT.iterdir()):
        if not entry.is_dir():
            continue
        sqlite_file = entry / f"{entry.name}.sqlite"
        if sqlite_file.exists():
            out.append(sqlite_file)
    return out


def _user_database_paths() -> List[Path]:
    if not USER_DATABASES_DIR.exists():
        return []
    return sorted(p for p in USER_DATABASES_DIR.glob("*.sqlite") if p.is_file())


def _db_path_for(db_id: str) -> Optional[Path]:
    bird = BIRD_DB_ROOT / db_id / f"{db_id}.sqlite"
    if bird.exists():
        return bird
    user = USER_DATABASES_DIR / f"{db_id}.sqlite"
    if user.exists():
        return user
    return None


def _db_type(path: Path) -> str:
    try:
        return "bird" if path.is_relative_to(BIRD_DB_ROOT) else "user"
    except AttributeError:
        try:
            path.relative_to(BIRD_DB_ROOT)
            return "bird"
        except ValueError:
            return "user"


def _file_size_mb(path: Path) -> float:
    try:
        return round(path.stat().st_size / 1024 / 1024, 2)
    except OSError:
        return 0.0


def _table_count(path: Path) -> int:
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence'"
        )
        n = cur.fetchone()[0]
        conn.close()
        return n
    except Exception:
        return 0


def _table_names(path: Path) -> List[str]:
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence' ORDER BY name"
        )
        names = [r[0] for r in cur.fetchall()]
        conn.close()
        return names
    except Exception:
        return []


def list_databases() -> List[DatabaseSummary]:
    out: List[DatabaseSummary] = []
    for p in _bird_database_paths() + _user_database_paths():
        db_id = p.stem
        out.append(
            DatabaseSummary(
                id=db_id,
                name=db_id.replace("_", " ").title(),
                type=_db_type(p),
                table_count=_table_count(p),
                size_mb=_file_size_mb(p),
            )
        )
    return out


def get_database(db_id: str) -> DatabaseDetailResponse:
    path = _db_path_for(db_id)
    if path is None:
        raise DatabaseNotFound(db_id)
    return DatabaseDetailResponse(
        id=db_id,
        name=db_id.replace("_", " ").title(),
        type=_db_type(path),
        table_count=_table_count(path),
        size_mb=_file_size_mb(path),
        tables=_table_names(path),
    )


def get_schema(db_id: str) -> DatabaseSchemaResponse:
    path = _db_path_for(db_id)
    if path is None:
        raise DatabaseNotFound(db_id)

    db_type = _db_type(path)

    db_info = None
    try:
        db_info = get_db_info(db_id)
    except (KeyError, FileNotFoundError):
        db_info = None

    if db_info is not None:
        tables = _schema_from_tables_json(db_info)
    else:
        tables = _schema_from_sqlite(path)

    return DatabaseSchemaResponse(
        db_id=db_id,
        name=db_id.replace("_", " ").title(),
        type=db_type,
        tables=tables,
    )


def _schema_from_tables_json(db_info: dict) -> List[TableSchema]:
    table_names = db_info["table_names_original"]
    column_names = db_info["column_names_original"]
    column_types = db_info["column_types"]
    primary_keys = db_info.get("primary_keys", [])
    foreign_keys = db_info.get("foreign_keys", [])

    tables_cols: List[List[ColumnInfo]] = [[] for _ in table_names]
    pk_idx_set = set()
    for pk in primary_keys:
        if isinstance(pk, list):
            pk_idx_set.update(pk)
        else:
            pk_idx_set.add(pk)

    fk_from_idx_set = {src for src, _ in foreign_keys}

    for col_idx, (tbl_idx, col_name) in enumerate(column_names):
        if tbl_idx < 0:
            continue
        col_type = column_types[col_idx] if col_idx < len(column_types) else "text"
        is_pk = col_idx in pk_idx_set
        is_fk = col_idx in fk_from_idx_set
        references = None
        if is_fk:
            for src, tgt in foreign_keys:
                if src == col_idx:
                    tgt_tbl_idx, tgt_col = column_names[tgt]
                    references = f"{table_names[tgt_tbl_idx]}.{tgt_col}"
                    break
        tables_cols[tbl_idx].append(
            ColumnInfo(
                name=col_name,
                type=col_type,
                is_primary_key=is_pk,
                is_foreign_key=is_fk,
                references=references,
            )
        )

    tables_pks: List[List[str]] = [[] for _ in table_names]
    for pk in primary_keys:
        if isinstance(pk, list):
            for col_idx in pk:
                tbl_idx, col_name = column_names[col_idx]
                if tbl_idx >= 0:
                    tables_pks[tbl_idx].append(col_name)
        else:
            tbl_idx, col_name = column_names[pk]
            if tbl_idx >= 0:
                tables_pks[tbl_idx].append(col_name)

    tables_fks: List[List[ForeignKeyRef]] = [[] for _ in table_names]
    for src, tgt in foreign_keys:
        src_tbl, src_col = column_names[src]
        tgt_tbl, tgt_col = column_names[tgt]
        if src_tbl >= 0 and tgt_tbl >= 0:
            tables_fks[src_tbl].append(
                ForeignKeyRef(
                    from_column=src_col,
                    to_table=table_names[tgt_tbl],
                    to_column=tgt_col,
                )
            )

    return [
        TableSchema(
            name=table_names[i],
            columns=tables_cols[i],
            primary_keys=tables_pks[i],
            foreign_keys=tables_fks[i],
        )
        for i in range(len(table_names))
    ]


def _schema_from_sqlite(path: Path) -> List[TableSchema]:
    out: List[TableSchema] = []
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    cur = conn.cursor()
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name != 'sqlite_sequence' ORDER BY name"
    )
    tables = [r[0] for r in cur.fetchall()]
    for t in tables:
        cur.execute(f"PRAGMA table_info(`{t}`)")
        col_rows = cur.fetchall()
        cur.execute(f"PRAGMA foreign_key_list(`{t}`)")
        fk_rows = cur.fetchall()
        fk_lookup = {r[3]: (r[2], r[4]) for r in fk_rows}

        columns: List[ColumnInfo] = []
        pks: List[str] = []
        fks: List[ForeignKeyRef] = []
        for _, name, ctype, _, _, pk in col_rows:
            if name in fk_lookup:
                to_tbl, to_col = fk_lookup[name]
                ref = f"{to_tbl}.{to_col}"
                fks.append(ForeignKeyRef(from_column=name, to_table=to_tbl, to_column=to_col))
                is_fk = True
            else:
                ref = None
                is_fk = False
            is_pk = bool(pk)
            if is_pk:
                pks.append(name)
            columns.append(
                ColumnInfo(
                    name=name, type=(ctype or "text").lower(),
                    is_primary_key=is_pk, is_foreign_key=is_fk, references=ref,
                )
            )
        out.append(TableSchema(name=t, columns=columns, primary_keys=pks, foreign_keys=fks))
    conn.close()
    return out


def preview_table(db_id: str, table: str, limit: int = 10,
                  include_total: bool = False) -> TablePreviewResponse:
    path = _db_path_for(db_id)
    if path is None:
        raise DatabaseNotFound(db_id)

    valid_tables = _table_names(path)
    if table not in valid_tables:
        raise TableNotFound(f"Table '{table}' not in database '{db_id}'")

    limit = max(1, min(limit, MAX_RESULT_ROWS))

    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.text_factory = lambda b: b.decode(errors="replace") if isinstance(b, bytes) else b
    cur = conn.cursor()
    cur.execute(f'SELECT * FROM "{table}" LIMIT {limit}')
    rows = cur.fetchall()
    columns = [d[0] for d in cur.description] if cur.description else []

    total = None
    if include_total:
        try:
            cur.execute(f'SELECT COUNT(*) FROM "{table}"')
            total = cur.fetchone()[0]
        except Exception:
            total = None
    conn.close()

    return TablePreviewResponse(
        db_id=db_id,
        table=table,
        columns=columns,
        rows=[list(r) for r in rows],
        row_count_returned=len(rows),
        total_row_count=total,
    )
