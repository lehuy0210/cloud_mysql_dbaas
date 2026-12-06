"""Input DTOs and validation for table and schema operations."""

import re
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ALLOWED_SQL_TYPES = {
    "INT",
    "BIGINT",
    "VARCHAR(255)",
    "VARCHAR(100)",
    "TEXT",
    "DOUBLE",
    "DECIMAL(10,2)",
    "TINYINT(1)",
    "BOOLEAN",
    "DATETIME",
    "DATE",
}


def sanitize_identifier(value: str, field_label: str = "Tên định danh") -> str:
    """Validate an identifier before it is interpolated into a MySQL statement."""
    if not isinstance(value, str):
        raise ValueError(f"{field_label} phải là chuỗi")
    clean_value = value.strip()
    if not re.fullmatch(r"[a-zA-Z0-9_]+", clean_value):
        raise ValueError(f"{field_label} chỉ được chứa chữ cái, số và dấu gạch dưới")
    if len(clean_value) > 64:
        raise ValueError(f"{field_label} không được vượt quá 64 ký tự")
    return clean_value


class TableManagerDTO(BaseModel):
    """Common strict input rules for table-management DTOs."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ColumnDefinitionDTO(TableManagerDTO):
    """Column definition used when creating a table."""

    name: str = Field(...)
    data_type: str = Field(default="VARCHAR(255)")
    is_nullable: bool = True
    default_value: Optional[str] = Field(default=None, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return sanitize_identifier(value, "Tên cột")

    @field_validator("data_type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        upper_type = value.upper()
        if upper_type not in ALLOWED_SQL_TYPES:
            raise ValueError(f"Kiểu dữ liệu '{value}' không được hỗ trợ")
        return upper_type


class CreateTableDTO(TableManagerDTO):
    """Request payload for creating a table."""

    table_name: str = Field(...)
    columns: List[ColumnDefinitionDTO] = Field(default_factory=list, max_length=64)

    @field_validator("table_name")
    @classmethod
    def validate_table_name(cls, value: str) -> str:
        return sanitize_identifier(value, "Tên bảng")

    @model_validator(mode="after")
    def validate_columns(self):
        names = [column.name.casefold() for column in self.columns]
        if "id" in names:
            raise ValueError("Tên cột 'id' đã được dùng làm khóa chính mặc định")
        if len(names) != len(set(names)):
            raise ValueError("Tên các cột không được trùng nhau")
        return self


class AddColumnDTO(TableManagerDTO):
    """Request payload for adding a column."""

    column_name: str = Field(...)
    data_type: str
    is_nullable: bool = True
    default_value: Optional[str] = Field(default=None, max_length=255)

    @field_validator("column_name")
    @classmethod
    def validate_column_name(cls, value: str) -> str:
        return sanitize_identifier(value, "Tên cột")

    @field_validator("data_type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        upper_type = value.upper()
        if upper_type not in ALLOWED_SQL_TYPES:
            raise ValueError(f"Kiểu dữ liệu '{value}' không được hỗ trợ")
        return upper_type


class ModifyColumnDTO(TableManagerDTO):
    """Request payload for changing a column's type and nullability."""

    new_data_type: str
    is_nullable: bool = True

    @field_validator("new_data_type")
    @classmethod
    def validate_type(cls, value: str) -> str:
        upper_type = value.upper()
        if upper_type not in ALLOWED_SQL_TYPES:
            raise ValueError(f"Kiểu dữ liệu '{value}' không được hỗ trợ")
        return upper_type


class RenameTableDTO(TableManagerDTO):
    """Request payload for renaming a table."""

    new_table_name: str = Field(...)

    @field_validator("new_table_name")
    @classmethod
    def validate_table_name(cls, value: str) -> str:
        return sanitize_identifier(value, "Tên bảng mới")
