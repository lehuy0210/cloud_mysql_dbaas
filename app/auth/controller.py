"""
Controller điều hướng yêu cầu HTTP liên quan đến phân hệ Xác thực (Auth).
Tuân thủ: AR-02 (Controller layer), AP-01, AP-02, AP-03, AP-05, SE-04.
"""

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from pydantic import ValidationError as PydanticValidationError

from app.auth.dto import LoginDTO, RegisterDTO
from app.auth.service import AuthService
from app.shared.constants import ErrorCode, HttpStatus
from app.shared.decorators import login_required
from app.shared.exceptions import ValidationError

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET"])
def login_view():
    """Giao diện đăng nhập."""
    if session.get("user_id"):
        return redirect(url_for("dashboard.dashboard_view"))
    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET"])
def register_view():
    """Giao diện đăng ký tài khoản."""
    if session.get("user_id"):
        return redirect(url_for("dashboard.dashboard_view"))
    return render_template("auth/register.html")


@auth_bp.route("/logout", methods=["GET"])
def logout_view():
    """Đăng xuất phiên làm việc."""
    session.clear()
    return redirect(url_for("auth.login_view"))


@auth_bp.route("/api/v1/auth/register", methods=["POST"])
def api_register():
    """
    API đăng ký người dùng mới.
    AP-05: Input DTO validation.
    """
    payload = request.get_json(silent=True) or {}
    try:
        dto = RegisterDTO(**payload)
    except PydanticValidationError as err:
        errors = [
            {"field": e["loc"][0], "issue": e["msg"]}
            for e in err.errors()
        ]
        raise ValidationError("Dữ liệu đăng ký không hợp lệ", details=errors)

    user = AuthService.register_user(email=dto.email, password=dto.password)
    return jsonify({"data": user}), HttpStatus.CREATED.value


@auth_bp.route("/api/v1/auth/login", methods=["POST"])
def api_login():
    """
    API đăng nhập hệ thống.
    AP-05: Input DTO validation.
    """
    payload = request.get_json(silent=True) or {}
    try:
        dto = LoginDTO(**payload)
    except PydanticValidationError as err:
        errors = [
            {"field": e["loc"][0], "issue": e["msg"]}
            for e in err.errors()
        ]
        raise ValidationError("Dữ liệu đăng nhập không hợp lệ", details=errors)

    client_ip = request.remote_addr
    user = AuthService.authenticate_user(
        email=dto.email,
        password=dto.password,
        ip_address=client_ip,
    )

    # Thiết lập phiên làm việc an toàn
    session.permanent = True
    session["user_id"] = user["id"]
    session["user_email"] = user["email"]
    session["user_role"] = user["role"]

    return jsonify({"data": user, "redirect": url_for("dashboard.dashboard_view")}), HttpStatus.OK.value


@auth_bp.route("/api/v1/auth/logout", methods=["POST"])
def api_logout():
    """API kết thúc phiên đăng nhập."""
    session.clear()
    return jsonify({"data": {"message": "Đã đăng xuất thành công"}}), HttpStatus.OK.value


@auth_bp.route("/api/v1/auth/me", methods=["GET"])
@login_required
def api_current_user():
    """API lấy thông tin người dùng đang đăng nhập (SE-13: DTO)."""
    user_id = session.get("user_id")
    profile = AuthService.get_user_profile(user_id=user_id)
    return jsonify({"data": profile}), HttpStatus.OK.value
