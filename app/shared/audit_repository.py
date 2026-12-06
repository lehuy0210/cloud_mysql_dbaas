"""
Repository ghi và đọc nhật ký kiểm toán hệ thống (Audit Logs).
Tuân thủ: SE-16 (Ghi nhật ký thao tác không sửa xóa), AR-02 (Data access layer).
"""

from typing import Any, Dict, List, Optional
from app.config import Config
from app.shared.mysql_connection import get_db_connection
from app.shared.serializers import serialize_mysql_rows


class AuditRepository:
    """Truy vấn bảng audit_logs trong CSDL quản trị cloud_dbaas_system."""

    @staticmethod
    def create_log(
        action: str,
        user_email: str,
        target_type: str,
        user_id: Optional[int] = None,
        target_id: Optional[str] = None,
        details: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> bool:
        """Ghi thêm một bản ghi vào bảng audit_logs (chỉ ghi thêm, không cập nhật/xóa)."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    INSERT INTO `audit_logs` (
                        `user_id`, `user_email`, `action`, `target_type`,
                        `target_id`, `details`, `ip_address`
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s);
                """
                cursor.execute(
                    query,
                    (
                        user_id,
                        user_email,
                        action,
                        target_type,
                        target_id,
                        details,
                        ip_address,
                    ),
                )
            return True
        finally:
            connection.close()

    @staticmethod
    def list_recent_logs(limit: int = 50) -> List[Dict[str, Any]]:
        """Lấy danh sách các nhật ký kiểm toán mới nhất phục vụ màn hình Admin."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `user_id`, `user_email`, `action`, `target_type`,
                           `target_id`, `details`, `ip_address`, `created_at`
                    FROM `audit_logs`
                    ORDER BY `id` DESC
                    LIMIT %s;
                """
                cursor.execute(query, (limit,))
                rows = cursor.fetchall()
                return serialize_mysql_rows(rows)
        finally:
            connection.close()
