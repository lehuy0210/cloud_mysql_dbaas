"""
Quản lý cấu hình toàn ứng dụng từ biến môi trường.
Tuân thủ: CF-01, CF-04, CF-05 (Dừng ngay khi khởi động nếu thiếu biến bắt buộc).
"""

import os
from dotenv import load_dotenv

# Nạp file .env nếu có
load_dotenv()


class Config:
    """Đối tượng cấu hình chính nạp từ môi trường hệ thống."""

    FLASK_ENV: str = os.getenv("FLASK_ENV", "development")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "")

    # Customer databases (data plane). Legacy MYSQL_* variables remain supported.
    MYSQL_HOST: str = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT: int = int(os.getenv("MYSQL_PORT", "3306"))
    # DBaaS service account for provisioning customer databases.
    MYSQL_USER: str = os.getenv(
        "MYSQL_USER",
        os.getenv("MYSQL_ADMIN_USER", os.getenv("MYSQL_ROOT_USER", "dbaas_admin")),
    )
    MYSQL_PASSWORD: str = os.getenv(
        "MYSQL_PASSWORD",
        os.getenv("MYSQL_ADMIN_PASSWORD", os.getenv("MYSQL_ROOT_PASSWORD", "")),
    )
    # Tương thích ngược với cấu hình cũ
    MYSQL_ROOT_USER: str = MYSQL_USER
    MYSQL_ROOT_PASSWORD: str = MYSQL_PASSWORD

    # System accounts, metadata, and audit logs (control plane).
    CONTROL_MYSQL_HOST: str = os.getenv("CONTROL_MYSQL_HOST") or MYSQL_HOST
    CONTROL_MYSQL_PORT: int = int(os.getenv("CONTROL_MYSQL_PORT") or str(MYSQL_PORT))
    CONTROL_MYSQL_USER: str = os.getenv("CONTROL_MYSQL_USER") or MYSQL_USER
    CONTROL_MYSQL_PASSWORD: str = os.getenv("CONTROL_MYSQL_PASSWORD") or MYSQL_PASSWORD
    SYSTEM_DB_NAME: str = os.getenv("SYSTEM_DB_NAME", "cloud_dbaas_system")

    # Web/App tier (AWS EC2)
    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "5000"))
    APP_PUBLIC_IP: str = os.getenv("APP_PUBLIC_IP", "127.0.0.1")

    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # Số reverse proxy đứng trước app (AWS: ALB + Nginx = 2; chạy local: 0).
    # Dùng để lấy đúng IP client từ header X-Forwarded-For.
    TRUSTED_PROXY_COUNT: int = int(os.getenv("TRUSTED_PROXY_COUNT", "0"))

    # Cấu hình bảo mật phiên (Session Security SE-07)
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    PERMANENT_SESSION_LIFETIME: int = 3600  # 1 giờ (SE-07)

    @classmethod
    def validate(cls) -> None:
        """Kiểm tra tính hợp lệ của cấu hình khi khởi động (CF-05)."""
        if not cls.SECRET_KEY:
            # Ở môi trường production, thiếu secret key là lỗi nghiêm trọng
            if cls.FLASK_ENV == "production":
                raise ValueError("CF-05: Thiếu biến môi trường bắt buộc 'SECRET_KEY' trong production!")
            cls.SECRET_KEY = "dev_default_secret_key_cloud_mysql_dbaas_2026"

        if not cls.MYSQL_HOST:
            raise ValueError("CF-05: Thiếu biến môi trường bắt buộc 'MYSQL_HOST'!")
        if not cls.CONTROL_MYSQL_HOST:
            raise ValueError("CF-05: Thiếu biến môi trường bắt buộc 'CONTROL_MYSQL_HOST'!")
