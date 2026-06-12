from typing import List, Optional
from pydantic import BaseModel, Field


class BookmarkCreate(BaseModel):
    name: str
    message_id: Optional[str] = None
    session_id: Optional[str] = None
    tags: Optional[List[str]] = None


class BookmarkInfo(BaseModel):
    id: str
    name: str
    message_id: Optional[str] = None
    session_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    created_at: str


class BookmarkListResponse(BaseModel):
    bookmarks: List[BookmarkInfo]
    total: int
