"""
Controller xử lý giao diện Dashboard và các API cấp phát CSDL.
Tuân thủ: AR-02, AP-01, AP-02, AP-03, AP-05, SE-05, SE-06.
"""

from flask import Blueprint, jsonify, render_template, request, session
from pydantic import ValidationError as PydanticValidationError

from app.auth.service import AuthService
from app.config import Config
from app.database_workspace.dto import CreateDatabaseDTO
from app.database_workspace.service import DatabaseWorkspaceService
from app.shared.audit_repository import AuditRepository
from app.shared.constants import HttpStatus
from app.shared.decorators import admin_required, login_required
from app.shared.exceptions import DatabaseOperationError, ValidationError
from app.shared.logger import app_logger
from app.shared.mysql_connection import check_mysql_health

db_workspace_bp = Blueprint("dashboard", __name__)


@db_workspace_bp.route("/dashboard", methods=["GET"])
@login_required
def dashboard_view():
    """Giao diện Dashboard quản lý danh sách CSDL."""
    user_id = session["user_id"]
    user_role = session["user_role"]
    try:
        databases = DatabaseWorkspaceService.list_databases(user_id=user_id, user_role=user_role)
    except DatabaseOperationError as err:
        app_logger.warning(f"Không tải được danh sách CSDL trên dashboard: {err}")
        databases = []
    mysql_health = check_mysql_health("data") if user_role == "admin" else None
    control_mysql_health = check_mysql_health("control") if user_role == "admin" else None
    return render_template(
        "database_workspace/dashboard.html",
        databases=databases,
        mysql_health=mysql_health,
        control_mysql_health=control_mysql_health,
        admin_mysql_user=Config.MYSQL_USER,
        admin_mysql_host=Config.MYSQL_HOST,
        admin_mysql_port=Config.MYSQL_PORT,
    )


@db_workspace_bp.route("/explorer/<int:db_id>", methods=["GET"])
@login_required
def explorer_view(db_id: int):
    """Giao diện Data Explorer và SQL Studio cho CSDL cụ thể."""
    user_id = session["user_id"]
    user_role = session["user_role"]
    database = DatabaseWorkspaceService.get_database_by_id(
        db_id=db_id,
        user_id=user_id,
        user_role=user_role,
    )
    return render_template(
        "database_workspace/explorer.html",
        database=database,
    )


@db_workspace_bp.route("/api/v1/databases", methods=["GET"])
@login_required
def api_list_databases():
    """API lấy danh sách CSDL của người dùng (AP-04)."""
    user_id = session["user_id"]
    user_role = session["user_role"]
    databases = DatabaseWorkspaceService.list_databases(user_id=user_id, user_role=user_role)
    return (
        jsonify(
            {
                "data": databases,
                "total": len(databases),
            }
        ),
        HttpStatus.OK.value,
    )


@db_workspace_bp.route("/api/v1/databases", methods=["POST"])
@login_required
def api_create_database():
    """API cấp phát CSDL MySQL mới trên Server 1 (AP-05)."""
    payload = request.get_json(silent=True) or {}
    try:
        dto = CreateDatabaseDTO(**payload)
    except PydanticValidationError as err:
        errors = [
            {"field": e["loc"][0], "issue": e["msg"]}
            for e in err.errors()
        ]
        raise ValidationError("Tên cơ sở dữ liệu không hợp lệ", details=errors)

    user_id = session["user_id"]
    user_email = session["user_email"]

    created_db = DatabaseWorkspaceService.create_database(
        owner_id=user_id,
        owner_email=user_email,
        display_name=dto.display_name,
    )

    return jsonify({"data": created_db}), HttpStatus.CREATED.value


@db_workspace_bp.route("/api/v1/databases/<int:db_id>", methods=["GET"])
@login_required
def api_get_database(db_id: int):
    """API lấy chi tiết thông tin CSDL và chuỗi kết nối (SE-06)."""
    user_id = session["user_id"]
    user_role = session["user_role"]
    database = DatabaseWorkspaceService.get_database_by_id(
        db_id=db_id,
        user_id=user_id,
        user_role=user_role,
    )
    return jsonify({"data": database}), HttpStatus.OK.value


@db_workspace_bp.route("/api/v1/databases/<int:db_id>", methods=["DELETE"])
@login_required
def api_delete_database(db_id: int):
    """API xóa hoàn toàn CSDL trên Server 1 (SE-06, SE-16)."""
    user_id = session["user_id"]
    user_role = session["user_role"]
    user_email = session["user_email"]

    DatabaseWorkspaceService.delete_database(
        db_id=db_id,
        user_id=user_id,
        user_role=user_role,
        user_email=user_email,
    )

    return (
        jsonify({"data": {"message": "Đã xóa cơ sở dữ liệu thành công"}}),
        HttpStatus.OK.value,
    )


@db_workspace_bp.route("/api/v1/servers/health", methods=["GET"])
def api_servers_health():
    """Health check cho MySQL control plane, data plane và ứng dụng web."""
    mysql_health = check_mysql_health("data")
    control_mysql_health = check_mysql_health("control")
    web_health = {
        "status": "online",
        "host": Config.APP_PUBLIC_IP,
        "port": Config.APP_PORT,
        "framework": "Flask 3.1 + Gunicorn",
    }
    return (
        jsonify(
            {
                "data": {
                    "database_server": mysql_health,
                    "control_database_server": control_mysql_health,
                    "web_server": web_health,
                }
            }
        ),
        HttpStatus.OK.value,
    )


# --- CÁC ENDPOINT DÀNH RIÊNG CHO QUẢN TRỊ VIÊN (ADMIN) ---


@db_workspace_bp.route("/api/v1/admin/users", methods=["GET"])
@admin_required
def api_admin_list_users():
    """API lấy danh sách toàn bộ người dùng cho Admin (SE-05, SE-13)."""
    users = AuthService.list_users()
    return jsonify({"data": users, "total": len(users)}), HttpStatus.OK.value


@db_workspace_bp.route("/api/v1/admin/users/<int:target_user_id>/status", methods=["PATCH"])
@admin_required
def api_admin_toggle_user_status(target_user_id: int):
    """API khóa hoặc mở khóa tài khoản người dùng bởi Admin (SE-16)."""
    payload = request.get_json(silent=True) or {}
    is_active = bool(payload.get("is_active", True))
    admin_email = session["user_email"]

    AuthService.toggle_user_status(
        user_id=target_user_id,
        is_active=is_active,
        admin_email=admin_email,
    )

    return (
        jsonify({"data": {"message": "Cập nhật trạng thái tài khoản thành công"}}),
        HttpStatus.OK.value,
    )


@db_workspace_bp.route("/api/v1/admin/audit-logs", methods=["GET"])
@admin_required
def api_admin_list_audit_logs():
    """API lấy danh sách nhật ký thao tác kiểm toán cho Admin (SE-16)."""
    raw_limit = request.args.get("limit", "50")
    limit = int(raw_limit) if raw_limit.isdigit() else 0
    if not 1 <= limit <= 500:
        raise ValidationError("Tham số limit phải là số nguyên từ 1 đến 500")
    logs = AuditRepository.list_recent_logs(limit=limit)
    return jsonify({"data": logs, "total": len(logs)}), HttpStatus.OK.value
