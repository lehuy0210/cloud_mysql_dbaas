"""
Khai báo hằng số và Enum tập trung cho toàn bộ hệ thống.
Tuân thủ: AR-07 (Cấm magic values), NM-03 (UPPER_SNAKE cho constants).
"""

from enum import Enum


class UserRole(str, Enum):
    """Phân quyền người dùng trong hệ thống (RBAC)."""
    ADMIN = "admin"
    CUSTOMER = "customer"


class AuditAction(str, Enum):
    """Các thao tác nhạy cảm bắt buộc phải ghi log kiểm toán theo quy định SE-16."""
    USER_REGISTER = "USER_REGISTER"
    USER_LOGIN = "USER_LOGIN"
    USER_LOGIN_FAILED = "USER_LOGIN_FAILED"
    USER_LOGOUT = "USER_LOGOUT"
    CREATE_DATABASE = "CREATE_DATABASE"
    DELETE_DATABASE = "DELETE_DATABASE"
    ADMIN_FORCE_DELETE_DB = "ADMIN_FORCE_DELETE_DB"
    TOGGLE_USER_STATUS = "TOGGLE_USER_STATUS"
    CREATE_TABLE = "CREATE_TABLE"
    DROP_TABLE = "DROP_TABLE"
    RENAME_TABLE = "RENAME_TABLE"
    ADD_COLUMN = "ADD_COLUMN"
    MODIFY_COLUMN = "MODIFY_COLUMN"
    DROP_COLUMN = "DROP_COLUMN"
    EXECUTE_SQL = "EXECUTE_SQL"
    INSERT_ROW = "INSERT_ROW"
    UPDATE_ROW = "UPDATE_ROW"
    DELETE_ROW = "DELETE_ROW"


class ErrorCode(str, Enum):
    """Mã lỗi trả về thống nhất theo chuẩn ER-05."""
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    DATABASE_ERROR = "DATABASE_ERROR"
    INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"
    RATE_LIMITED = "RATE_LIMITED"


class HttpStatus(int, Enum):
    """Mã HTTP status code chuẩn theo Phụ lục D của quy chế."""
    OK = 200
    CREATED = 201
    NO_CONTENT = 204
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    CONFLICT = 409
    UNPROCESSABLE_ENTITY = 422
    TOO_MANY_REQUESTS = 429
    INTERNAL_SERVER_ERROR = 500
    SERVICE_UNAVAILABLE = 503
