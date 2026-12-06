"""
Cấu hình Logger tập trung cho toàn bộ ứng dụng.
Tuân thủ: ER-06 (Dùng logging chuẩn, cấm print), ER-07 (Không log secret), ER-08 (Log có context).
Hỗ trợ UTF-8 an toàn trên mọi hệ điều hành (Windows/Linux).
"""

import logging
import sys
from typing import Any, Optional

# Đảm bảo stdout hỗ trợ UTF-8 đầy đủ cho tiếng Việt trên Windows
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def setup_logger(name: str = "cloud_dbaas", level: str = "INFO") -> logging.Logger:
    """Khởi tạo và cấu hình logging định dạng chuẩn."""
    logger = logging.getLogger(name)

    if not logger.handlers:
        logger.setLevel(getattr(logging, level.upper(), logging.INFO))

        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(getattr(logging, level.upper(), logging.INFO))

        formatter = logging.Formatter(
            fmt="[%(asctime)s] [%(levelname)s] [%(name)s] [%(filename)s:%(lineno)d] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger


# Instance logger mặc định sử dụng trong các service và repository
app_logger = setup_logger()


def log_audit_event(
    action: str,
    user_email: str,
    target: str,
    details: Optional[Any] = None,
    level: str = "info",
) -> None:
    """Ghi log thao tác có đầy đủ ngữ cảnh danh tính người dùng (ER-08)."""
    message = f"AuditAction={action} | User={user_email} | Target={target} | Details={details or 'None'}"
    if level == "error":
        app_logger.error(message)
    elif level == "warning":
        app_logger.warning(message)
    else:
        app_logger.info(message)
