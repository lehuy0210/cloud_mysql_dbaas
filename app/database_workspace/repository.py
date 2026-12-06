"""
Repository truy xuất bảng user_databases trong CSDL quản trị cloud_dbaas_system.
Tuân thủ: AR-02 (Data access only), SE-03 (Parameterized queries).
"""

from typing import Any, Dict, List, Optional
from app.config import Config
from app.shared.mysql_connection import get_db_connection
from app.shared.serializers import serialize_mysql_row, serialize_mysql_rows


class DatabaseMetaRepository:
    """Truy vấn metadata các CSDL người dùng được lưu trên CSDL quản trị."""

    @staticmethod
    def find_by_id(db_id: int) -> Optional[Dict[str, Any]]:
        """Lấy thông tin CSDL theo ID."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `owner_id`, `owner_email`, `display_name`,
                           `physical_db_name`, `db_username`, `db_password`,
                           `connection_string`, `created_at`
                    FROM `user_databases`
                    WHERE `id` = %s;
                """
                cursor.execute(query, (db_id,))
                row = cursor.fetchone()
                return serialize_mysql_row(row) if row else None
        finally:
            connection.close()

    @staticmethod
    def find_by_physical_name(physical_name: str) -> Optional[Dict[str, Any]]:
        """Tìm CSDL theo tên vật lý trên Server 1."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `owner_id`, `owner_email`, `display_name`,
                           `physical_db_name`, `db_username`, `created_at`
                    FROM `user_databases`
                    WHERE `physical_db_name` = %s;
                """
                cursor.execute(query, (physical_name,))
                row = cursor.fetchone()
                return serialize_mysql_row(row) if row else None
        finally:
            connection.close()

    @staticmethod
    def list_by_owner_id(owner_id: int) -> List[Dict[str, Any]]:
        """Lấy danh sách các CSDL thuộc quyền sở hữu của một người dùng (SE-06)."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `owner_id`, `owner_email`, `display_name`,
                           `physical_db_name`, `db_username`, `db_password`,
                           `connection_string`, `created_at`
                    FROM `user_databases`
                    WHERE `owner_id` = %s
                    ORDER BY `id` DESC;
                """
                cursor.execute(query, (owner_id,))
                rows = cursor.fetchall()
                return serialize_mysql_rows(rows)
        finally:
            connection.close()

    @staticmethod
    def list_all() -> List[Dict[str, Any]]:
        """Lấy toàn bộ danh sách CSDL của tất cả khách hàng (chỉ dành cho Admin)."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    SELECT `id`, `owner_id`, `owner_email`, `display_name`,
                           `physical_db_name`, `db_username`, `db_password`,
                           `connection_string`, `created_at`
                    FROM `user_databases`
                    ORDER BY `id` DESC;
                """
                cursor.execute(query)
                rows = cursor.fetchall()
                return serialize_mysql_rows(rows)
        finally:
            connection.close()

    @staticmethod
    def create_database_record(
        owner_id: int,
        owner_email: str,
        display_name: str,
        physical_db_name: str,
        db_username: str,
        db_password: str,
        connection_string: str,
    ) -> int:
        """Lưu bản ghi metadata CSDL mới được cấp phát."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = """
                    INSERT INTO `user_databases` (
                        `owner_id`, `owner_email`, `display_name`,
                        `physical_db_name`, `db_username`, `db_password`,
                        `connection_string`
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s);
                """
                cursor.execute(
                    query,
                    (
                        owner_id,
                        owner_email,
                        display_name,
                        physical_db_name,
                        db_username,
                        db_password,
                        connection_string,
                    ),
                )
                return cursor.lastrowid
        finally:
            connection.close()

    @staticmethod
    def delete_database_record(db_id: int) -> bool:
        """Xóa bản ghi metadata của CSDL khỏi bảng user_databases."""
        connection = get_db_connection(db_name=Config.SYSTEM_DB_NAME, connection_role="control")
        try:
            with connection.cursor() as cursor:
                query = "DELETE FROM `user_databases` WHERE `id` = %s;"
                cursor.execute(query, (db_id,))
                return cursor.rowcount > 0
        finally:
            connection.close()
