"""
Repository thao tác trực tiếp với bảng users trong CSDL quản trị.
Tuân thủ: AR-02 (Data access only), SE-03 (Parameterized queries), SE-13.
"""

from typing import Any, Dict, List, Optional
from app.config import Config
from app.shared.mysql_connection import get_db_connection
from app.shared.serializers import serialize_mysql_row, serialize_mysql_rows


class UserRepository:
    """Lớp truy xuất dữ liệu tài khoản người dùng."""

    @staticmethod
    def find_by_email(email: str) -> Optional[Dict[str, Any]]:
        """Tìm tài khoản người dùng theo email (kèm password_hash để xác thực nội bộ)."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `email`, `password_hash`, `role`, `is_active`, `created_at`
                    FROM `users`
                    WHERE `email` = %s;
                """
                cursor.execute(query, (email,))
                row = cursor.fetchone()
                return serialize_mysql_row(row) if row else None
        finally:
            connection.close()

    @staticmethod
    def find_by_id(user_id: int) -> Optional[Dict[str, Any]]:
        """Tìm thông tin tài khoản theo ID (SE-13: không trả password_hash)."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `email`, `role`, `is_active`, `created_at`
                    FROM `users`
                    WHERE `id` = %s;
                """
                cursor.execute(query, (user_id,))
                row = cursor.fetchone()
                return serialize_mysql_row(row) if row else None
        finally:
            connection.close()

    @staticmethod
    def create_user(email: str, password_hash: str, role: str) -> int:
        """Tạo mới một bản ghi tài khoản người dùng."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    INSERT INTO `users` (`email`, `password_hash`, `role`, `is_active`)
                    VALUES (%s, %s, %s, 1);
                """
                cursor.execute(query, (email, password_hash, role))
                return cursor.lastrowid
        finally:
            connection.close()

    @staticmethod
    def list_all_users() -> List[Dict[str, Any]]:
        """Lấy toàn bộ danh sách người dùng cho Quản trị viên (SE-13: không trả password_hash)."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `email`, `role`, `is_active`, `created_at`, `updated_at`
                    FROM `users`
                    ORDER BY `id` ASC;
                """
                cursor.execute(query)
                rows = cursor.fetchall()
                return serialize_mysql_rows(rows)
        finally:
            connection.close()

    @staticmethod
    def update_active_status(user_id: int, is_active: bool) -> bool:
        """Kích hoạt hoặc vô hiệu hóa tài khoản người dùng."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    UPDATE `users`
                    SET `is_active` = %s
                    WHERE `id` = %s;
                """
                cursor.execute(query, (1 if is_active else 0, user_id))
                return cursor.rowcount > 0
        finally:
            connection.close()
