from typing import List, Optional, Dict, Any

from api.storage import metadata
from api.schemas.bookmark import BookmarkCreate, BookmarkInfo


class BookmarkNotFound(Exception):
    pass


class InvalidBookmarkTarget(Exception):
    pass


def create(req: BookmarkCreate) -> BookmarkInfo:
    if not req.message_id and not req.session_id:
        raise InvalidBookmarkTarget(
            "A bookmark must reference at least one of: message_id, session_id"
        )
    if req.message_id and metadata.get_message(req.message_id) is None:
        raise InvalidBookmarkTarget(f"Message '{req.message_id}' not found")
    if req.session_id and metadata.get_session(req.session_id) is None:
        raise InvalidBookmarkTarget(f"Session '{req.session_id}' not found")

    row = metadata.create_bookmark(
        name=req.name,
        message_id=req.message_id,
        session_id=req.session_id,
        tags=req.tags,
    )
    return _to_info(row)


def list_all(
    session_id: Optional[str] = None,
    message_id: Optional[str] = None,
    limit: int = 200,
) -> List[BookmarkInfo]:
    rows = metadata.list_bookmarks(
        session_id=session_id, message_id=message_id, limit=limit
    )
    return [_to_info(r) for r in rows]


def get(bookmark_id: str) -> Optional[BookmarkInfo]:
    row = metadata.get_bookmark(bookmark_id)
    return _to_info(row) if row else None


def delete(bookmark_id: str) -> bool:
    return metadata.delete_bookmark(bookmark_id)


def _to_info(row: Dict[str, Any]) -> BookmarkInfo:
    return BookmarkInfo(
        id=row["id"],
        name=row["name"],
        message_id=row.get("message_id"),
        session_id=row.get("session_id"),
        tags=row.get("tags") or [],
        created_at=row["created_at"],
    )
