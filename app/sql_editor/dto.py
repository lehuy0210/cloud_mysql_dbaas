"""Input DTOs for the SQL editor, paginated grid, and row operations."""

from typing import Any, Dict, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.table_manager.dto import sanitize_identifier


class SqlEditorDTO(BaseModel):
    """Common strict input rules for SQL editor requests."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, populate_by_name=True)


class ExecuteSqlDTO(SqlEditorDTO):
    """Request payload for running one SQL statement."""

    sql: str = Field(..., min_length=1, max_length=10000)

    @field_validator("sql")
    @classmethod
    def validate_sql(cls, value: str) -> str:
        clean_sql = value.strip()
        if not clean_sql:
            raise ValueError("Câu lệnh SQL không được để trống")
        return clean_sql


class TableDataQueryDTO(SqlEditorDTO):
    """Validated pagination and sorting parameters for the data grid."""

    page: int = Field(default=1, ge=1, le=1000000)
    page_size: int = Field(default=25, alias="pageSize", ge=10, le=50)
    sort_by: Optional[str] = Field(default=None, alias="sortBy", min_length=1, max_length=64)
    sort_order: str = Field(default="ASC", alias="sortOrder")

    @field_validator("page_size")
    @classmethod
    def validate_page_size(cls, value: int) -> int:
        if value not in {10, 25, 50}:
            raise ValueError("Số dòng mỗi trang chỉ được là 10, 25 hoặc 50")
        return value

    @field_validator("sort_by")
    @classmethod
    def validate_sort_column(cls, value: Optional[str]) -> Optional[str]:
        return sanitize_identifier(value, "Tên cột sắp xếp") if value is not None else None

    @field_validator("sort_order")
    @classmethod
    def validate_sort_order(cls, value: str) -> str:
        upper_value = value.upper()
        if upper_value not in {"ASC", "DESC"}:
            raise ValueError("Thứ tự sắp xếp chỉ được là ASC hoặc DESC")
        return upper_value


class InsertRowDTO(SqlEditorDTO):
    """Request payload for inserting a row."""

    row_data: Dict[str, Any] = Field(..., min_length=1, max_length=100)

    @field_validator("row_data")
    @classmethod
    def validate_column_names(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        for column_name in value:
            sanitize_identifier(column_name, "Tên cột")
        return value


class UpdateRowDTO(SqlEditorDTO):
    """Request payload for updating a row identified by its primary key."""

    pk_col: str = Field(..., min_length=1, max_length=64)
    pk_val: Any
    update_data: Dict[str, Any] = Field(..., min_length=1, max_length=100)

    @field_validator("pk_col")
    @classmethod
    def validate_primary_key_name(cls, value: str) -> str:
        return sanitize_identifier(value, "Cột khóa chính")

    @field_validator("pk_val")
    @classmethod
    def validate_primary_key_value(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Giá trị khóa chính không được để trống")
        return value

    @field_validator("update_data")
    @classmethod
    def validate_column_names(cls, value: Dict[str, Any]) -> Dict[str, Any]:
        for column_name in value:
            sanitize_identifier(column_name, "Tên cột")
        return value


class DeleteRowDTO(SqlEditorDTO):
    """Request payload for deleting a row identified by its primary key."""

    pk_col: str = Field(..., min_length=1, max_length=64)
    pk_val: Any

    @field_validator("pk_col")
    @classmethod
    def validate_primary_key_name(cls, value: str) -> str:
        return sanitize_identifier(value, "Cột khóa chính")

    @field_validator("pk_val")
    @classmethod
    def validate_primary_key_value(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("Giá trị khóa chính không được để trống")
        return value
