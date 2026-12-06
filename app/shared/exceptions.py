"""
Định nghĩa hệ thống Custom Exceptions nghiệp vụ.
Tuân thủ: ER-05, ER-09 (Định nghĩa exception nghiệp vụ riêng biệt).
"""

from typing import Any, Dict, List, Optional
from app.shared.constants import ErrorCode, HttpStatus


class DBaaSException(Exception):
    """Lớp Exception cơ sở cho các lỗi nghiệp vụ trong hệ thống."""

    def __init__(
        self,
        message: str,
        code: ErrorCode = ErrorCode.INTERNAL_SERVER_ERROR,
        status_code: HttpStatus = HttpStatus.INTERNAL_SERVER_ERROR,
        details: Optional[List[Dict[str, Any]]] = None,
    ):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or []

    def to_dict(self) -> Dict[str, Any]:
        """Chuyển đổi exception thành payload JSON chuẩn ER-05."""
        return {
            "error": {
                "code": self.code.value,
                "message": self.message,
                "details": self.details,
            }
        }


class ValidationError(DBaaSException):
    """Lỗi dữ liệu đầu vào không hợp lệ (SE-04, AP-05)."""

    def __init__(self, message: str, details: Optional[List[Dict[str, Any]]] = None):
        super().__init__(
            message=message,
            code=ErrorCode.VALIDATION_ERROR,
            status_code=HttpStatus.BAD_REQUEST,
            details=details,
        )


class AuthenticationError(DBaaSException):
    """Lỗi xác thực người dùng (chưa đăng nhập hoặc thông tin không hợp lệ)."""

    def __init__(self, message: str = "Tài khoản hoặc mật khẩu không chính xác"):
        super().__init__(
            message=message,
            code=ErrorCode.UNAUTHORIZED,
            status_code=HttpStatus.UNAUTHORIZED,
        )


class ForbiddenError(DBaaSException):
    """Lỗi phân quyền truy cập hoặc vi phạm IDOR (SE-05, SE-06)."""

    def __init__(self, message: str = "Bạn không có quyền thực hiện thao tác này"):
        super().__init__(
            message=message,
            code=ErrorCode.FORBIDDEN,
            status_code=HttpStatus.FORBIDDEN,
        )


class NotFoundError(DBaaSException):
    """Lỗi tài nguyên không tìm thấy."""

    def __init__(self, message: str = "Tài nguyên yêu cầu không tồn tại"):
        super().__init__(
            message=message,
            code=ErrorCode.NOT_FOUND,
            status_code=HttpStatus.NOT_FOUND,
        )


class ConflictError(DBaaSException):
    """Lỗi xung đột dữ liệu (trùng tên database, trùng email, ca bị trùng...)."""

    def __init__(self, message: str):
        super().__init__(
            message=message,
            code=ErrorCode.CONFLICT,
            status_code=HttpStatus.CONFLICT,
        )


class DatabaseOperationError(DBaaSException):
    """Lỗi khi thực thi lệnh SQL hoặc kết nối máy chủ MySQL trên Server 1."""

    def __init__(self, message: str, details: Optional[List[Dict[str, Any]]] = None):
        super().__init__(
            message=message,
            code=ErrorCode.DATABASE_ERROR,
            status_code=HttpStatus.BAD_REQUEST,
            details=details,
        )


class RateLimitError(DBaaSException):
    """Lỗi vượt ngưỡng số lần thử đăng nhập cho phép (SE-11)."""

    def __init__(self, message: str = "Bạn đã thử sai quá số lần cho phép. Vui lòng thử lại sau"):
        super().__init__(
            message=message,
            code=ErrorCode.RATE_LIMITED,
            status_code=HttpStatus.TOO_MANY_REQUESTS,
        )
