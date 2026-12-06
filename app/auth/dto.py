"""
Data Transfer Objects (DTO) cho phân hệ Xác thực.
Tuân thủ: AP-05 (Mọi endpoint ghi dữ liệu phải có input DTO kèm validation), SE-04.
"""

import re
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class RegisterDTO(BaseModel):
    """DTO cho yêu cầu đăng ký tài khoản mới."""

    email: str = Field(..., description="Địa chỉ email hợp lệ của người dùng")
    password: str = Field(..., min_length=6, max_length=64, description="Mật khẩu từ 6 đến 64 ký tự")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        clean_email = value.strip().lower()
        email_pattern = r"^[\w\.-]+@[\w\.-]+\.\w+$"
        if not re.match(email_pattern, clean_email):
            raise ValueError("Địa chỉ email không đúng định dạng chuẩn (ví dụ: user@example.com)")
        return clean_email

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if len(value) < 6:
            raise ValueError("Mật khẩu phải chứa ít nhất 6 ký tự")
        return value


class LoginDTO(BaseModel):
    """DTO cho yêu cầu đăng nhập hệ thống."""

    email: str = Field(..., description="Địa chỉ email đăng nhập")
    password: str = Field(..., description="Mật khẩu tài khoản")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        clean_email = value.strip().lower()
        if not clean_email:
            raise ValueError("Vui lòng nhập địa chỉ email")
        return clean_email

    @field_validator("password")
    @classmethod
    def check_password_present(cls, value: str) -> str:
        if not value:
            raise ValueError("Vui lòng nhập mật khẩu")
        return value
