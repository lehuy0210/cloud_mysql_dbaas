"""
Quản lý kết nối MySQL tới Máy chủ Server 1 (AWS EC2 Instance 1).
Tuân thủ: PF-03, PF-04 (Giải phóng tài nguyên), SE-01, SE-02, DP-08 (/health check).
"""

import time
from typing import Any, Dict, Optional
import bcrypt
import pymysql
from pymysql.cursors import DictCursor

from app.config import Config
from app.shared.constants import UserRole
from app.shared.exceptions import DatabaseOperationError
from app.shared.logger import app_logger


def get_db_connection(
    db_name: Optional[str] = None,
    user: Optional[str] = None,
    password: Optional[str] = None,
    connection_role: str = "data",
) -> pymysql.Connection:
    """
    Create a MySQL connection to the customer data plane or system control plane.
    Existing callers default to the customer data plane.
    Tự động giải phóng khi dùng trong khối context manager `with`.
    """
    if connection_role == "control":
        host = Config.CONTROL_MYSQL_HOST
        port = Config.CONTROL_MYSQL_PORT
        default_user = Config.CONTROL_MYSQL_USER
        default_password = Config.CONTROL_MYSQL_PASSWORD
        server_label = "Control Plane"
    elif connection_role == "data":
        host = Config.MYSQL_HOST
        port = Config.MYSQL_PORT
        default_user = Config.MYSQL_USER
        default_password = Config.MYSQL_PASSWORD
        server_label = "Data Plane"
    else:
        raise ValueError("connection_role must be 'control' or 'data'")

    conn_user = user or default_user
    conn_password = password if password is not None else default_password

    try:
        connection = pymysql.connect(
            host=host,
            port=port,
            user=conn_user,
            password=conn_password,
            database=db_name,
            charset="utf8mb4",
            cursorclass=DictCursor,
            connect_timeout=5,
            autocommit=True,
        )
        return connection
    except pymysql.MySQLError as err:
        app_logger.error(
            f"Lỗi kết nối MySQL {server_label} ({host}:{port}) với user '{conn_user}': {err}"
        )
        raise DatabaseOperationError(f"Không thể kết nối đến MySQL {server_label}: {err}")


def check_mysql_health(connection_role: str = "data") -> Dict[str, Any]:
    """Check status and latency for one MySQL plane."""
    if connection_role not in {"control", "data"}:
        raise ValueError("connection_role must be 'control' or 'data'")

    host = Config.CONTROL_MYSQL_HOST if connection_role == "control" else Config.MYSQL_HOST
    port = Config.CONTROL_MYSQL_PORT if connection_role == "control" else Config.MYSQL_PORT
    server_label = "Control Plane" if connection_role == "control" else "Data Plane"
    start_time = time.time()
    try:
        connection = get_db_connection(connection_role=connection_role)
        with connection.cursor() as cursor:
            cursor.execute("SELECT VERSION() AS version;")
            result = cursor.fetchone()
            version = result["version"] if result else "Unknown"
        connection.close()
        latency_ms = round((time.time() - start_time) * 1000, 2)
        return {
            "status": "online",
            "host": host,
            "port": port,
            "version": version,
            "latency_ms": latency_ms,
        }
    except Exception as err:
        app_logger.warning(f"Health check MySQL {server_label} thất bại: {err}")
        return {
            "status": "offline",
            "host": host,
            "port": port,
            "version": None,
            "latency_ms": None,
            "error": str(err),
        }


def init_system_database() -> None:
    """
    Tự động khởi tạo CSDL quản trị `cloud_dbaas_system`, các bảng hệ thống
    và tạo tài khoản Admin mặc định nếu chưa tồn tại.
    """
    app_logger.info("Bắt đầu khởi tạo CSDL quản trị hệ thống cloud_dbaas_system...")
    try:
        # 1. Kết nối không chọn database để tạo database nếu chưa có
        connection = get_db_connection(db_name=None, connection_role="control")
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{Config.SYSTEM_DB_NAME}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            )
            cursor.execute(f"USE `{Config.SYSTEM_DB_NAME}`;")

            # 2. Tạo bảng users
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS `users` (
                    `id` INT AUTO_INCREMENT PRIMARY KEY,
                    `email` VARCHAR(191) NOT NULL UNIQUE,
                    `password_hash` VARCHAR(255) NOT NULL,
                    `role` ENUM('customer', 'admin') NOT NULL DEFAULT 'customer',
                    `is_active` TINYINT(1) NOT NULL DEFAULT 1,
                    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX `idx_users_role` (`role`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                """
            )

            # 3. Tạo bảng user_databases
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS `user_databases` (
                    `id` INT AUTO_INCREMENT PRIMARY KEY,
                    `owner_id` INT NOT NULL,
                    `owner_email` VARCHAR(191) NOT NULL,
                    `display_name` VARCHAR(100) NOT NULL,
                    `physical_db_name` VARCHAR(120) NOT NULL UNIQUE,
                    `db_username` VARCHAR(64) NOT NULL,
                    `db_password` VARCHAR(64) NOT NULL,
                    `connection_string` TEXT NOT NULL,
                    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX `idx_user_databases_owner` (`owner_id`),
                    CONSTRAINT `fk_user_databases_owner`
                        FOREIGN KEY (`owner_id`) REFERENCES `users` (`id`)
                        ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                """
            )

            # 4. Tạo bảng audit_logs
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS `audit_logs` (
                    `id` INT AUTO_INCREMENT PRIMARY KEY,
                    `user_id` INT NULL,
                    `user_email` VARCHAR(191) NOT NULL,
                    `action` VARCHAR(50) NOT NULL,
                    `target_type` VARCHAR(50) NOT NULL,
                    `target_id` VARCHAR(120) NULL,
                    `details` TEXT NULL,
                    `ip_address` VARCHAR(45) NULL,
                    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX `idx_audit_logs_user` (`user_id`),
                    INDEX `idx_audit_logs_action` (`action`),
                    INDEX `idx_audit_logs_created_at` (`created_at`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                """
            )

            # 5. Khởi tạo hoặc cập nhật tài khoản demo cũ sang credential đang công bố
            ensure_default_admin(cursor)

        connection.close()
        app_logger.info("Khởi tạo CSDL quản trị hệ thống hoàn tất thành công.")
    except Exception as err:
        app_logger.error(f"Khởi tạo CSDL quản trị hệ thống thất bại: {err}")
        # Không throw crash để ứng dụng vẫn hiển thị thông báo kết nối nếu máy chủ MySQL chưa sẵn sàng


def ensure_default_admin(cursor) -> None:
    """Create the demo administrator or migrate its previous default password."""
    admin_email = "admin@dbaas.com"
    admin_password = "Admin@123"
    cursor.execute(
        "SELECT `id`, `password_hash` FROM `users` WHERE `email` = %s;",
        (admin_email,),
    )
    admin_user = cursor.fetchone()

    if not admin_user:
        password_hash = bcrypt.hashpw(
            admin_password.encode("utf-8"),
            bcrypt.gensalt(12),
        ).decode("utf-8")
        # INSERT IGNORE: nhiều Gunicorn worker khởi động đồng thời cùng chạy hàm này;
        # worker nào chậm hơn sẽ bỏ qua thay vì báo lỗi Duplicate entry.
        cursor.execute(
            """
            INSERT IGNORE INTO `users` (`email`, `password_hash`, `role`, `is_active`)
            VALUES (%s, %s, %s, 1);
            """,
            (admin_email, password_hash, UserRole.ADMIN.value),
        )
        if cursor.rowcount:
            app_logger.info(f"Đã tạo tài khoản quản trị mặc định: {admin_email}")
        return

    current_hash = admin_user["password_hash"]
    try:
        uses_previous_default = bcrypt.checkpw(
            b"admin123",
            current_hash.encode("utf-8"),
        )
    except (ValueError, TypeError) as err:
        app_logger.warning(f"Không thể kiểm tra hash tài khoản quản trị mặc định: {err}")
        return

    if uses_previous_default:
        password_hash = bcrypt.hashpw(
            admin_password.encode("utf-8"),
            bcrypt.gensalt(12),
        ).decode("utf-8")
        cursor.execute(
            "UPDATE `users` SET `password_hash` = %s WHERE `id` = %s;",
            (password_hash, admin_user["id"]),
        )
        app_logger.info(f"Đã cập nhật mật khẩu mặc định của tài khoản {admin_email}")
