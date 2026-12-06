"""
Decorators phân quyền và bảo vệ Endpoint.
Tuân thủ: SE-05 (Phân quyền kiểm ở server trên từng endpoint), SE-06 (Kiểm soát truy cập).
"""

from functools import wraps
from typing import Any, Callable
from flask import jsonify, redirect, request, session, url_for

from app.shared.constants import ErrorCode, HttpStatus, UserRole


def login_required(func: Callable) -> Callable:
    """Yêu cầu người dùng phải đăng nhập trước khi truy cập."""
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not session.get("user_id"):
            # Nếu là yêu cầu API JSON
            if request.path.startswith("/api/") or request.is_json:
                return (
                    jsonify(
                        {
                            "error": {
                                "code": ErrorCode.UNAUTHORIZED.value,
                                "message": "Vui lòng đăng nhập để tiếp tục",
                                "details": [],
                            }
                        }
                    ),
                    HttpStatus.UNAUTHORIZED.value,
                )
            # Nếu là truy cập trang giao diện HTML
            return redirect(url_for("auth.login_view", next=request.path))
        return func(*args, **kwargs)

    return wrapper


def admin_required(func: Callable) -> Callable:
    """Yêu cầu người dùng phải có vai trò Admin trước khi thực thi."""
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if not session.get("user_id"):
            if request.path.startswith("/api/") or request.is_json:
                return (
                    jsonify(
                        {
                            "error": {
                                "code": ErrorCode.UNAUTHORIZED.value,
                                "message": "Vui lòng đăng nhập với tài khoản Quản trị viên",
                                "details": [],
                            }
                        }
                    ),
                    HttpStatus.UNAUTHORIZED.value,
                )
            return redirect(url_for("auth.login_view", next=request.path))

        if session.get("user_role") != UserRole.ADMIN.value:
            if request.path.startswith("/api/") or request.is_json:
                return (
                    jsonify(
                        {
                            "error": {
                                "code": ErrorCode.FORBIDDEN.value,
                                "message": "Chỉ Quản trị viên hệ thống mới có quyền truy cập khu vực này",
                                "details": [],
                            }
                        }
                    ),
                    HttpStatus.FORBIDDEN.value,
                )
            return redirect(url_for("dashboard.dashboard_view"))

        return func(*args, **kwargs)

    return wrapper
