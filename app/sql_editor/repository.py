"""MySQL repository for SQL execution and table-grid CRUD."""

from typing import Any, Dict, List, Optional

import pymysql

from app.shared.exceptions import DatabaseOperationError, NotFoundError, ValidationError
from app.shared.logger import app_logger
from app.shared.mysql_connection import get_db_connection
from app.table_manager.dto import sanitize_identifier


class SqlEditorRepository:
    """Data-access operations used by the SQL editor and grid viewer."""

    @staticmethod
    def _get_grid_columns(cursor: Any, physical_db_name: str, table_name: str) -> List[Dict[str, Any]]:
        """Return the column metadata required to render the grid."""
        cursor.execute(
            """
            SELECT `column_name` AS `name`,
                   `data_type` AS `type`,
                   `column_key` AS `key`,
                   `is_nullable` AS `is_nullable`
            FROM `information_schema`.`columns`
            WHERE `table_schema` = %s AND `table_name` = %s
            ORDER BY `ordinal_position` ASC;
            """,
            (physical_db_name, table_name),
        )
        columns = cursor.fetchall()
        if not columns:
            raise NotFoundError(f"Bảng '{table_name}' không tồn tại trong cơ sở dữ liệu")
        return columns

    @staticmethod
    def execute_sql(
        physical_db_name: str,
        sql: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute one SQL statement and return either rows or affected-row metadata."""
        if db_user:
            connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
        else:
            connection = get_db_connection(db_name=physical_db_name)
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql)
                if cursor.description is not None:
                    return {
                        "is_query": True,
                        "columns": [column[0] for column in cursor.description],
                        "rows": cursor.fetchall(),
                    }
                return {"is_query": False, "affected_rows": cursor.rowcount}
        except pymysql.MySQLError as err:
            app_logger.warning("SQL execution failed for database %s: %s", physical_db_name, err)
            raise DatabaseOperationError(
                "Không thể thực thi câu lệnh SQL. Vui lòng kiểm tra cú pháp hoặc quyền truy cập."
            ) from err
        finally:
            connection.close()

    @staticmethod
    def get_table_data(
        physical_db_name: str,
        table_name: str,
        page: int,
        page_size: int,
        sort_by: Optional[str],
        sort_order: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Read one bounded page of rows and column metadata from a table."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        if page < 1:
            raise ValidationError("Trang phải bắt đầu từ 1")
        if page_size not in {10, 25, 50}:
            raise ValidationError("Số dòng mỗi trang chỉ được là 10, 25 hoặc 50")
        if sort_order not in {"ASC", "DESC"}:
            raise ValidationError("Thứ tự sắp xếp chỉ được là ASC hoặc DESC")
        if db_user:
            connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
        else:
            connection = get_db_connection(db_name=physical_db_name)
        try:
            with connection.cursor() as cursor:
                columns = SqlEditorRepository._get_grid_columns(cursor, physical_db_name, safe_table)
                column_names = {column["name"] for column in columns}
                if sort_by is not None and sort_by not in column_names:
                    raise ValidationError("Cột sắp xếp không tồn tại trong bảng")

                cursor.execute(f"SELECT COUNT(*) AS `total` FROM `{safe_table}`;")
                total_row = cursor.fetchone()
                total = total_row["total"] if total_row else 0

                order_clause = ""
                if sort_by is not None:
                    safe_sort_column = sanitize_identifier(sort_by, "Tên cột sắp xếp")
                    order_clause = f"ORDER BY `{safe_sort_column}` {sort_order}"
                elif "id" in column_names:
                    order_clause = "ORDER BY `id` DESC"

                offset = (page - 1) * page_size
                cursor.execute(
                    f"SELECT * FROM `{safe_table}` {order_clause} LIMIT %s OFFSET %s;",
                    (page_size, offset),
                )
                return {
                    "columns": columns,
                    "rows": cursor.fetchall(),
                    "page": page,
                    "pageSize": page_size,
                    "total": total,
                }
        except pymysql.MySQLError as err:
            app_logger.error("Could not read table %s: %s", safe_table, err)
            raise DatabaseOperationError(f"Không thể đọc dữ liệu bảng '{safe_table}'.") from err
        finally:
            connection.close()

    @staticmethod
    def _get_column_metadata(cursor: Any, physical_db_name: str, table_name: str) -> List[Dict[str, Any]]:
        """Load column names and key metadata for safe row operations."""
        cursor.execute(
            """
            SELECT `column_name` AS `column_name`,
                   `column_key` AS `column_key`,
                   `extra` AS `extra`
            FROM `information_schema`.`columns`
            WHERE `table_schema` = %s AND `table_name` = %s
            ORDER BY `ordinal_position` ASC;
            """,
            (physical_db_name, table_name),
        )
        columns = cursor.fetchall()
        if not columns:
            raise NotFoundError(f"Bảng '{table_name}' không tồn tại trong cơ sở dữ liệu")
        return columns

    @staticmethod
    def insert_row(
        physical_db_name: str,
        table_name: str,
        row_data: Dict[str, Any],
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> int:
        """Insert a row using bound values and columns verified against table metadata."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        if db_user:
            connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
        else:
            connection = get_db_connection(db_name=physical_db_name)
        try:
            with connection.cursor() as cursor:
                columns = SqlEditorRepository._get_column_metadata(cursor, physical_db_name, safe_table)
                column_map = {column["column_name"]: column for column in columns}
                unknown_columns = set(row_data) - column_map.keys()
                if unknown_columns:
                    raise ValidationError("Dữ liệu chứa cột không tồn tại trong bảng")

                insert_columns: List[str] = []
                values: List[Any] = []
                for column_name, value in row_data.items():
                    safe_column = sanitize_identifier(column_name, "Tên cột")
                    metadata = column_map[safe_column]
                    is_auto_increment = "auto_increment" in (metadata["extra"] or "").lower()
                    if is_auto_increment and value in (None, ""):
                        continue
                    insert_columns.append(f"`{safe_column}`")
                    values.append(None if value == "" else value)

                if not insert_columns:
                    raise ValidationError("Không có giá trị hợp lệ để thêm vào bảng")

                placeholders = ", ".join(["%s"] * len(values))
                query = (
                    f"INSERT INTO `{safe_table}` ({', '.join(insert_columns)}) "
                    f"VALUES ({placeholders});"
                )
                cursor.execute(query, tuple(values))
                return cursor.lastrowid
        except pymysql.MySQLError as err:
            app_logger.error("Could not insert a row into table %s: %s", safe_table, err)
            raise DatabaseOperationError("Không thể thêm dòng dữ liệu vào bảng.") from err
        finally:
            connection.close()

    @staticmethod
    def _validate_single_primary_key(
        columns: List[Dict[str, Any]],
        primary_key: str,
        table_name: str,
    ) -> str:
        """Require an existing, single-column primary key for row mutation."""
        primary_keys = [column["column_name"] for column in columns if column["column_key"] == "PRI"]
        if len(primary_keys) != 1 or primary_keys[0] != primary_key:
            raise ValidationError("Thao tác dòng yêu cầu đúng một cột khóa chính trong bảng")
        return sanitize_identifier(primary_key, "Cột khóa chính")

    @staticmethod
    def update_row(
        physical_db_name: str,
        table_name: str,
        primary_key: str,
        primary_value: Any,
        update_data: Dict[str, Any],
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> int:
        """Update a row using bound values and a verified single-column primary key."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        if db_user:
            connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
        else:
            connection = get_db_connection(db_name=physical_db_name)
        try:
            with connection.cursor() as cursor:
                columns = SqlEditorRepository._get_column_metadata(cursor, physical_db_name, safe_table)
                safe_primary_key = SqlEditorRepository._validate_single_primary_key(
                    columns, primary_key, safe_table
                )
                column_names = {column["column_name"] for column in columns}
                unknown_columns = set(update_data) - column_names
                if unknown_columns:
                    raise ValidationError("Dữ liệu cập nhật chứa cột không tồn tại trong bảng")

                assignments: List[str] = []
                values: List[Any] = []
                for column_name, value in update_data.items():
                    safe_column = sanitize_identifier(column_name, "Tên cột")
                    if safe_column == safe_primary_key:
                        continue
                    assignments.append(f"`{safe_column}` = %s")
                    values.append(None if value == "" else value)
                if not assignments:
                    raise ValidationError("Không có trường nào để cập nhật")

                values.append(primary_value)
                query = (
                    f"UPDATE `{safe_table}` SET {', '.join(assignments)} "
                    f"WHERE `{safe_primary_key}` = %s;"
                )
                cursor.execute(query, tuple(values))
                return cursor.rowcount
        except pymysql.MySQLError as err:
            app_logger.error("Could not update a row in table %s: %s", safe_table, err)
            raise DatabaseOperationError("Không thể cập nhật dòng dữ liệu.") from err
        finally:
            connection.close()

    @staticmethod
    def delete_row(
        physical_db_name: str,
        table_name: str,
        primary_key: str,
        primary_value: Any,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> int:
        """Delete a row using a verified single-column primary key."""
        safe_table = sanitize_identifier(table_name, "Tên bảng")
        if db_user:
            connection = get_db_connection(db_name=physical_db_name, user=db_user, password=db_password)
        else:
            connection = get_db_connection(db_name=physical_db_name)
        try:
            with connection.cursor() as cursor:
                columns = SqlEditorRepository._get_column_metadata(cursor, physical_db_name, safe_table)
                safe_primary_key = SqlEditorRepository._validate_single_primary_key(
                    columns, primary_key, safe_table
                )
                cursor.execute(
                    f"DELETE FROM `{safe_table}` WHERE `{safe_primary_key}` = %s;",
                    (primary_value,),
                )
                return cursor.rowcount
        except pymysql.MySQLError as err:
            app_logger.error("Could not delete a row from table %s: %s", safe_table, err)
            raise DatabaseOperationError("Không thể xóa dòng dữ liệu.") from err
        finally:
            connection.close()
