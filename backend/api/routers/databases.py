from fastapi import APIRouter, HTTPException, Query, UploadFile, File, Form

from api.config import USER_DATABASES_DIR
from api.schemas.database import (
    DatabaseListResponse, DatabaseDetailResponse,
    DatabaseSchemaResponse, TablePreviewResponse,
)
from api.services import database_service, upload_service, preprocess_service

router = APIRouter(prefix="/api/databases", tags=["databases"])


@router.get("", response_model=DatabaseListResponse)
def list_databases():
    dbs = database_service.list_databases()
    return DatabaseListResponse(databases=dbs, total=len(dbs))


@router.post("/upload", response_model=DatabaseDetailResponse)
def upload_database(
    file: UploadFile = File(..., description="A SQLite (.sqlite/.db) file to upload"),
    replace: bool = Form(False, description="Overwrite if id already exists"),
):
    try:
        db_id = upload_service.save_uploaded(file, replace=replace)
    except upload_service.DatabaseAlreadyExists as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except upload_service.UploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    saved_path = USER_DATABASES_DIR / f"{db_id}.sqlite"

    try:
        preprocess_service.preprocess_database(db_id, saved_path)
    except preprocess_service.PreprocessError:
        pass
    except Exception as exc:
        try: saved_path.unlink(missing_ok=True)
        except Exception: pass
        meta = preprocess_service.metadata_path(db_id)
        try: meta.unlink(missing_ok=True)
        except Exception: pass
        raise HTTPException(
            status_code=500,
            detail=f"Preprocessing crashed and the upload was rolled back: {exc}",
        )

    return database_service.get_database(db_id)


@router.post("/{db_id}/preprocess")
def reprocess_database(db_id: str):
    try:
        db_summary = database_service.get_database(db_id)
    except database_service.DatabaseNotFound:
        raise HTTPException(status_code=404, detail=f"Database '{db_id}' not found")

    if db_summary.type != "user":
        raise HTTPException(
            status_code=400,
            detail="Only user-uploaded databases need preprocessing — BIRD databases ship with their own metadata.",
        )

    try:
        payload = preprocess_service.preprocess_database(
            db_id, USER_DATABASES_DIR / f"{db_id}.sqlite",
        )
    except preprocess_service.PreprocessError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    return {
        "db_id": db_id,
        "preprocessed_at": payload["preprocessed_at"],
        "table_count": len(payload["tables"]),
        "fk_count": len(payload["foreign_keys"]),
        "sampled_columns": len(payload["example_values"]),
    }


@router.get("/{db_id}", response_model=DatabaseDetailResponse)
def get_database(db_id: str):
    try:
        return database_service.get_database(db_id)
    except database_service.DatabaseNotFound:
        raise HTTPException(status_code=404, detail=f"Database '{db_id}' not found")


@router.get("/{db_id}/schema", response_model=DatabaseSchemaResponse)
def get_schema(db_id: str):
    try:
        return database_service.get_schema(db_id)
    except database_service.DatabaseNotFound:
        raise HTTPException(status_code=404, detail=f"Database '{db_id}' not found")


@router.get(
    "/{db_id}/tables/{table}/preview",
    response_model=TablePreviewResponse,
)
def preview_table(
    db_id: str,
    table: str,
    limit: int = Query(10, ge=1, le=1000, description="Number of rows to return"),
    include_total: bool = Query(False, description="Also return total row count"),
):
    try:
        return database_service.preview_table(db_id, table, limit=limit, include_total=include_total)
    except database_service.DatabaseNotFound:
        raise HTTPException(status_code=404, detail=f"Database '{db_id}' not found")
    except database_service.TableNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/{db_id}")
def delete_database(db_id: str):
    try:
        upload_service.delete_user_database(db_id)
    except upload_service.UserDatabaseNotFound:
        raise HTTPException(status_code=404, detail=f"User database '{db_id}' not found")
    except upload_service.CannotDeleteBuiltIn as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    meta = preprocess_service.metadata_path(db_id)
    if meta.exists():
        try: meta.unlink()
        except Exception: pass

    return {"deleted": True, "id": db_id}
