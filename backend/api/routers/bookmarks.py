from typing import Optional
from fastapi import APIRouter, HTTPException, Query

from api.schemas.bookmark import BookmarkCreate, BookmarkInfo, BookmarkListResponse
from api.services import bookmark_service

router = APIRouter(prefix="/api/bookmarks", tags=["bookmarks"])


@router.post("", response_model=BookmarkInfo)
def create_bookmark(req: BookmarkCreate):
    try:
        return bookmark_service.create(req)
    except bookmark_service.InvalidBookmarkTarget as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("", response_model=BookmarkListResponse)
def list_bookmarks(
    session_id: Optional[str] = Query(None),
    message_id: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=1000),
):
    bookmarks = bookmark_service.list_all(
        session_id=session_id, message_id=message_id, limit=limit
    )
    return BookmarkListResponse(bookmarks=bookmarks, total=len(bookmarks))


@router.get("/{bookmark_id}", response_model=BookmarkInfo)
def get_bookmark(bookmark_id: str):
    b = bookmark_service.get(bookmark_id)
    if b is None:
        raise HTTPException(status_code=404, detail=f"Bookmark '{bookmark_id}' not found")
    return b


@router.delete("/{bookmark_id}")
def delete_bookmark(bookmark_id: str):
    if not bookmark_service.delete(bookmark_id):
        raise HTTPException(status_code=404, detail=f"Bookmark '{bookmark_id}' not found")
    return {"deleted": True, "id": bookmark_id}
