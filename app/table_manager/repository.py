"""MySQL repository for table listing and schema DDL."""

from typing import Any, Dict, List, Optional, Sequence, Tuple

import pymysql

from app.shared.exceptions import DatabaseOperationError, NotFoundError, ValidationError
from app.shared.logger import app_logger
from app.shared.mysql_connection import get_db_connection
from app.table_manager.dto import ALLOWED_SQL_TYPES, sanitize_identifier


def _run_ddl(
    physical_db_name: str,
    query: str,
    parameters: Optional[Sequence[Any]],
    operation: str,
    db_user: Optional[str] = None,
    db_password: Optional[str] = None,
) -> None:
    """Execute one DDL statement and translate MySQL failures for the API layer."""
    if db_user:
        connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
    else:
        connection = get_db_connection(db_name=physical_db_name)
    try:
        with connection.cursor() as cursor:
            cursor.execute(query, parameters)
    except pymysql.MySQLError as err:
        app_logger.error("MySQL %s failed for database %s: %s", operation, physical_db_name, err)
        raise DatabaseOperationError(f"Không thể {operation}. Vui lòng kiểm tra dữ liệu và quyền truy cập.") from err
    finally:
        connection.close()


class TableManagerRepository:
    """Queries and DDL statements for customer-owned MySQL tables."""

    @staticmethod
    def list_tables(
        physical_db_name: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return table metadata for the selected database."""
        if db_user:
            connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
        else:
            connection = get_db_connection(db_name=physical_db_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT `table_name` AS `name`,
                           COALESCE(`table_rows`, 0) AS `row_count`,
                           ROUND((`data_length` + `index_length`) / 1024, 2) AS `size_kb`,
                           COALESCE(`engine`, 'InnoDB') AS `engine`,
                           `create_time` AS `created_at`
                    FROM `information_schema`.`tables`
                    WHERE `table_schema` = %s
                    ORDER BY `table_name` ASC;
                    """,
                    (physical_db_name,),
                )
                return cursor.fetchall()
        except pymysql.MySQLError as err:
            app_logger.error("Could not list tables in database %s: %s", physical_db_name, err)
            raise DatabaseOperationError("Không thể đọc danh sách bảng.") from err
        finally:
            connection.close()

    @staticmethod
    def describe_table(
        physical_db_name: str,
        table_name: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return DESCRIBE metadata for a validated table name."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        if db_user:
            connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
        else:
            connection = get_db_connection(db_name=physical_db_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute(f"DESCRIBE `{safe_table}`;")
                columns = cursor.fetchall()
                if not columns:
                    raise NotFoundError(f"Bảng '{safe_table}' không tồn tại")
                return columns
        except pymysql.MySQLError as err:
            app_logger.error("Could not describe table %s: %s", safe_table, err)
            raise DatabaseOperationError(f"Không thể lấy cấu trúc bảng '{safe_table}'.") from err
        finally:
            connection.close()

    @staticmethod
    def create_table(
        physical_db_name: str,
        table_name: str,
        columns: List[Dict[str, Any]],
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> None:
        """Create a table with the standard auto-increment primary key."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        definitions = ["`id` INT NOT NULL AUTO_INCREMENT PRIMARY KEY"]
        parameters: List[Any] = []

        for column in columns:
            safe_column = sanitize_identifier(column["name"], "Tên cột")
            data_type = column["data_type"]
            if data_type not in ALLOWED_SQL_TYPES:
                raise ValidationError("Kiểu dữ liệu cột không được hỗ trợ")
            null_clause = "NULL" if column.get("is_nullable", True) else "NOT NULL"
            definition = f"`{safe_column}` {data_type} {null_clause}"
            default_value = column.get("default_value")
            if default_value is not None:
                definition += " DEFAULT %s"
                parameters.append(default_value)
            definitions.append(definition)

        query = (
            f"CREATE TABLE `{safe_table}` ({', '.join(definitions)}) "
            "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;"
        )
        _run_ddl(
            physical_db_name,
            query,
            parameters or None,
            "tạo bảng",
            db_user=db_user,
            db_password=db_password,
        )

    @staticmethod
    def drop_table(
        physical_db_name: str,
        table_name: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> None:
        """Drop a table if it exists."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        _run_ddl(
            physical_db_name,
            f"DROP TABLE IF EXISTS `{safe_table}`;",
            None,
            "xóa bảng",
            db_user=db_user,
            db_password=db_password,
        )

    @staticmethod
    def rename_table(
        physical_db_name: str,
        old_name: str,
        new_name: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> None:
        """Rename a table after validating both identifiers."""
        safe_old_name = sanitize_identifier(old_name, "Tên bảng cũ")
        safe_new_name = sanitize_identifier(new_name, "Tên bảng mới")
        _run_ddl(
            physical_db_name,
            f"RENAME TABLE `{safe_old_name}` TO `{safe_new_name}`;",
            None,
            "đổi tên bảng",
            db_user=db_user,
            db_password=db_password,
        )

    @staticmethod
    def add_column(
        physical_db_name: str,
        table_name: str,
        column_name: str,
        data_type: str,
        is_nullable: bool,
        default_value: Optional[str],
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> None:
        """Add a validated column and parameterize its optional default value."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        safe_column = sanitize_identifier(column_name, "Tên cột")
        if data_type not in ALLOWED_SQL_TYPES:
            raise ValidationError("Kiểu dữ liệu cột không được hỗ trợ")
        null_clause = "NULL" if is_nullable else "NOT NULL"
        query = f"ALTER TABLE `{safe_table}` ADD COLUMN `{safe_column}` {data_type} {null_clause}"
        parameters: Optional[Tuple[Any, ...]] = None
        if default_value is not None:
            query += " DEFAULT %s"
            parameters = (default_value,)
        _run_ddl(
            physical_db_name,
            query + ";",
            parameters,
            "thêm cột",
            db_user=db_user,
            db_password=db_password,
        )

    @staticmethod
    def modify_column(
        physical_db_name: str,
        table_name: str,
        column_name: str,
        data_type: str,
        is_nullable: bool,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> None:
        """Change a column's type and nullability."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        safe_column = sanitize_identifier(column_name, "Tên cột")
        if data_type not in ALLOWED_SQL_TYPES:
            raise ValidationError("Kiểu dữ liệu cột không được hỗ trợ")
        null_clause = "NULL" if is_nullable else "NOT NULL"
        _run_ddl(
            physical_db_name,
            f"ALTER TABLE `{safe_table}` MODIFY COLUMN `{safe_column}` {data_type} {null_clause};",
            None,
            "cập nhật cột",
            db_user=db_user,
            db_password=db_password,
        )

    @staticmethod
    def drop_column(
        physical_db_name: str,
        table_name: str,
        column_name: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> None:
        """Drop a validated column from a table."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        safe_column = sanitize_identifier(column_name, "Tên cột")
        _run_ddl(
            physical_db_name,
            f"ALTER TABLE `{safe_table}` DROP COLUMN `{safe_column}`;",
            None,
            "xóa cột",
            db_user=db_user,
            db_password=db_password,
        )
