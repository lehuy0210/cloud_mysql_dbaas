"""
Khởi tạo và cấu hình Flask Application Factory.
Tuân thủ: AR-01, AR-02, ER-03 (Global Exception Handler), ER-04, ER-05, DP-08 (/health endpoint).
"""

from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from app.auth.controller import auth_bp
from app.config import Config
from app.database_workspace.controller import db_workspace_bp
from app.shared.constants import ErrorCode, HttpStatus
from app.shared.exceptions import DBaaSException
from app.shared.logger import app_logger, setup_logger
from app.shared.mysql_connection import check_mysql_health, init_system_database
from app.sql_editor.controller import sql_bp
from app.table_manager.controller import table_bp


def create_app() -> Flask:
    """Tạo và cấu hình thực thể ứng dụng Flask."""
    # Kiểm tra biến môi trường bắt buộc khi khởi động (CF-05)
    Config.validate()

    app = Flask(__name__, template_folder="templates", static_folder="static")

    # Sau ALB + Nginx, request.remote_addr luôn là 127.0.0.1.
    # ProxyFix đọc IP client thật từ X-Forwarded-For, chỉ tin đúng số proxy đã cấu hình.
    if Config.TRUSTED_PROXY_COUNT > 0:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=Config.TRUSTED_PROXY_COUNT,
            x_proto=Config.TRUSTED_PROXY_COUNT,
        )

    # Cấu hình bảo mật ứng dụng và phiên (SE-07)
    app.config["SECRET_KEY"] = Config.SECRET_KEY
    app.config["SESSION_COOKIE_HTTPONLY"] = Config.SESSION_COOKIE_HTTPONLY
    app.config["SESSION_COOKIE_SAMESITE"] = Config.SESSION_COOKIE_SAMESITE
    app.config["PERMANENT_SESSION_LIFETIME"] = Config.PERMANENT_SESSION_LIFETIME

    # Khởi tạo hệ thống logging chuẩn (ER-06)
    setup_logger(level=Config.LOG_LEVEL)

    # Đăng ký các Blueprints chức năng
    app.register_blueprint(auth_bp)
    app.register_blueprint(db_workspace_bp)
    app.register_blueprint(table_bp)
    app.register_blueprint(sql_bp)

    # ER-03 & ER-05: Global Exception Handlers trả format lỗi thống nhất
    @app.errorhandler(DBaaSException)
    def handle_business_exception(err: DBaaSException):
        """Xử lý các ngoại lệ nghiệp vụ có chủ đích."""
        return jsonify(err.to_dict()), err.status_code.value

    @app.errorhandler(404)
    def handle_not_found(err):
        """Xử lý lỗi đường dẫn hoặc tài nguyên 404."""
        if request.path.startswith("/api/") or request.is_json:
            return (
                jsonify(
                    {
                        "error": {
                            "code": ErrorCode.NOT_FOUND.value,
                            "message": "Đường dẫn API hoặc tài nguyên không tồn tại",
                            "details": [],
                        }
                    }
                ),
                HttpStatus.NOT_FOUND.value,
            )
        return redirect(url_for("dashboard.dashboard_view"))

    @app.errorhandler(500)
    def handle_server_error(err):
        """
        Xử lý lỗi server không lường trước (500).
        ER-04: Cấm trả stack trace hoặc SQL thô về client!
        """
        app_logger.error(f"Lỗi máy chủ nội bộ không mong muốn: {err}", exc_info=True)
        return (
            jsonify(
                {
                    "error": {
                        "code": ErrorCode.INTERNAL_SERVER_ERROR.value,
                        "message": "Đã xảy ra lỗi máy chủ nội bộ. Vui lòng liên hệ quản trị viên.",
                        "details": [],
                    }
                }
            ),
            HttpStatus.INTERNAL_SERVER_ERROR.value,
        )

    # Route gốc điều hướng thông minh
    @app.route("/", methods=["GET"])
    def index():
        if session.get("user_id"):
            return redirect(url_for("dashboard.dashboard_view"))
        return redirect(url_for("auth.login_view"))

    # DP-08: Health Check Endpoint phục vụ giám sát và ALB.
    # Trả 503 khi MySQL không kết nối được để ALB đánh dấu target unhealthy.
    @app.route("/health", methods=["GET"])
    def health_check():
        mysql_status = check_mysql_health("data")
        control_mysql_status = check_mysql_health("control")
        is_healthy = (
            mysql_status["status"] == "online" and control_mysql_status["status"] == "online"
        )
        return (
            jsonify(
                {
                    "app": "Cloud MySQL DBaaS Portal",
                    "status": "UP" if is_healthy else "DOWN",
                    "mysql_data_plane": mysql_status,
                    "mysql_control_plane": control_mysql_status,
                }
            ),
            HttpStatus.OK.value if is_healthy else HttpStatus.SERVICE_UNAVAILABLE.value,
        )

    # Khởi tạo CSDL quản trị hệ thống nếu chưa có
    with app.app_context():
        try:
            init_system_database()
        except Exception as exc:
            app_logger.warning(f"Chưa thể kết nối CSDL khi khởi động ứng dụng: {exc}")

    return app
