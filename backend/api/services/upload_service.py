import re
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import BinaryIO, List, Optional

from fastapi import UploadFile

from api.config import USER_DATABASES_DIR, BIRD_DB_ROOT, MAX_UPLOAD_SIZE_MB


SQLITE_MAGIC = b"SQLite format 3\x00"
MAX_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024
_SAFE_NAME = re.compile(r"[^a-zA-Z0-9_\-]+")


class UploadError(Exception):
    pass


class DatabaseAlreadyExists(UploadError):
    pass


class UserDatabaseNotFound(Exception):
    pass


class CannotDeleteBuiltIn(Exception):
    pass


def _sanitize_db_id(raw: str) -> str:
    stem = Path(raw).stem
    cleaned = _SAFE_NAME.sub("_", stem).strip("_-").lower()
    if not cleaned:
        raise UploadError("Filename contains no valid characters")
    return cleaned


def _reserved_bird_ids() -> set:
    if not BIRD_DB_ROOT.exists():
        return set()
    return {p.name for p in BIRD_DB_ROOT.iterdir() if p.is_dir()}


def _validate_sqlite_file(path: Path) -> None:
    if path.stat().st_size < 100:
        raise UploadError("File too small to be a valid SQLite database")

    with open(path, "rb") as f:
        head = f.read(16)
    if head != SQLITE_MAGIC:
        raise UploadError("Not a valid SQLite file (magic bytes mismatch)")

    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM sqlite_master")
        cur.fetchone()
        conn.close()
    except Exception as e:
        raise UploadError(f"SQLite open failed: {e}")


def save_uploaded(upload: UploadFile, replace: bool = False) -> str:
    if upload.filename is None:
        raise UploadError("Missing filename")
    if not (upload.filename.lower().endswith(".sqlite")
            or upload.filename.lower().endswith(".db")):
        raise UploadError("Only .sqlite or .db files are accepted")

    db_id = _sanitize_db_id(upload.filename)
    if db_id in _reserved_bird_ids():
        raise UploadError(
            f"'{db_id}' is a reserved BIRD database id. Rename your file."
        )

    target = USER_DATABASES_DIR / f"{db_id}.sqlite"
    if target.exists() and not replace:
        raise DatabaseAlreadyExists(
            f"Database '{db_id}' already exists. Pass replace=true to overwrite."
        )

    USER_DATABASES_DIR.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(
        dir=USER_DATABASES_DIR, suffix=".tmp", delete=False
    )
    try:
        total = 0
        chunk = upload.file.read(64 * 1024)
        while chunk:
            total += len(chunk)
            if total > MAX_BYTES:
                raise UploadError(
                    f"File exceeds max upload size of {MAX_UPLOAD_SIZE_MB} MB"
                )
            tmp.write(chunk)
            chunk = upload.file.read(64 * 1024)
        tmp.close()
        tmp_path = Path(tmp.name)
        _validate_sqlite_file(tmp_path)
        if target.exists():
            target.unlink()
        shutil.move(str(tmp_path), str(target))
        return db_id
    except Exception:
        try:
            Path(tmp.name).unlink(missing_ok=True)
        except Exception:
            pass
        raise


def delete_user_database(db_id: str) -> bool:
    if db_id in _reserved_bird_ids():
        raise CannotDeleteBuiltIn(
            f"'{db_id}' is a BIRD built-in database — cannot delete."
        )
    target = USER_DATABASES_DIR / f"{db_id}.sqlite"
    if not target.exists():
        raise UserDatabaseNotFound(db_id)
    target.unlink()
    return True


def list_user_databases() -> List[str]:
    if not USER_DATABASES_DIR.exists():
        return []
    return sorted(p.stem for p in USER_DATABASES_DIR.glob("*.sqlite"))
