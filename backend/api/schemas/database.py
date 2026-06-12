from typing import List, Optional, Any
from pydantic import BaseModel, Field


class DatabaseSummary(BaseModel):
    id: str
    name: str
    type: str
    table_count: int
    size_mb: Optional[float] = None


class DatabaseListResponse(BaseModel):
    databases: List[DatabaseSummary]
    total: int


class ColumnInfo(BaseModel):
    name: str
    type: str
    is_primary_key: bool = False
    is_foreign_key: bool = False
    references: Optional[str] = None


class ForeignKeyRef(BaseModel):
    from_column: str
    to_table: str
    to_column: str


class TableSchema(BaseModel):
    name: str
    columns: List[ColumnInfo]
    primary_keys: List[str] = Field(default_factory=list)
    foreign_keys: List[ForeignKeyRef] = Field(default_factory=list)
    row_count: Optional[int] = None


class DatabaseSchemaResponse(BaseModel):
    db_id: str
    name: str
    type: str
    tables: List[TableSchema]


class DatabaseDetailResponse(DatabaseSummary):
    tables: List[str]


class TablePreviewResponse(BaseModel):
    db_id: str
    table: str
    columns: List[str]
    rows: List[List[Any]]
    row_count_returned: int
    total_row_count: Optional[int] = None
