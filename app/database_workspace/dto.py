"""
Data Transfer Objects cho phân hệ Cấp phát Cơ sở dữ liệu.
Tuân thủ: AP-05 (Input DTO validation), SE-04 (Validate server-side).
"""

import re
from pydantic import BaseModel, Field, field_validator


class CreateDatabaseDTO(BaseModel):
    """DTO nhận dữ liệu yêu cầu tạo mới CSDL MySQL trên Server 1."""

    display_name: str = Field(
        ...,
        min_length=3,
        max_length=40,
        description="Tên CSDL hiển thị (từ 3 đến 40 ký tự chữ, số và dấu gạch dưới)",
    )

    @field_validator("display_name")
    @classmethod
    def validate_database_name(cls, value: str) -> str:
        clean_name = value.strip().lower()
        if not re.match(r"^[a-zA-Z0-9_]+$", clean_name):
            raise ValueError("Tên cơ sở dữ liệu chỉ được chứa chữ cái không dấu, chữ số và dấu gạch dưới")
        return clean_name
