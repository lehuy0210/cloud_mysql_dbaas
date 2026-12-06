"""Business rules for SQL execution and editable table-grid data."""

from time import perf_counter
from typing import Any, Dict, Optional

from pydantic import ValidationError as PydanticValidationError

from app.shared.audit_repository import AuditRepository
from app.shared.constants import AuditAction
from app.shared.exceptions import ValidationError
from app.shared.serializers import serialize_mysql_rows
from app.shared.validation import translate_pydantic_error
from app.sql_editor.dto import (
    DeleteRowDTO,
    ExecuteSqlDTO,
    InsertRowDTO,
    TableDataQueryDTO,
    UpdateRowDTO,
)
from app.sql_editor.repository import SqlEditorRepository
from app.table_manager.dto import sanitize_identifier


def _validate_identifier(value: str, label: str) -> str:
    """Translate invalid SQL identifiers into a client-safe validation error."""
    try:
        return sanitize_identifier(value, label)
    except ValueError as err:
        raise ValidationError(str(err)) from err


def _query_result(result: Dict[str, Any], execution_time_ms: float) -> Dict[str, Any]:
    """Build the public result shape for a read query."""
    rows = serialize_mysql_rows(result["rows"])
    return {
        "is_query": True,
        "columns": result["columns"],
        "rows": rows,
        "row_count": len(rows),
        "execution_time_ms": execution_time_ms,
    }


def _audit_sql_mutation(
    physical_db_name: str,
    statement: str,
    affected_rows: int,
    user_email: str,
) -> None:
    """Record a SQL mutation without storing the submitted SQL text."""
    statement_type = statement.split(None, 1)[0].upper()
    AuditRepository.create_log(
        action=AuditAction.EXECUTE_SQL.value,
        user_email=user_email,
        target_type="sql",
        target_id=physical_db_name,
        details=f"Loại câu lệnh: {statement_type}; số dòng ảnh hưởng: {affected_rows}",
    )


class SqlEditorService:
    """Validate SQL editor operations, call repositories, and audit mutations."""

    @staticmethod
    def execute_sql(
        physical_db_name: str,
        sql: str,
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute a SQL statement and report rows or affected rows with elapsed time.

        Args:
            physical_db_name: Physical MySQL database name.
            sql: SQL statement submitted by the user.
            user_email: Identity used to audit data-changing statements.
            db_user: Optional MySQL username to connect as (Customer or Service account).
            db_password: Optional MySQL password for db_user.
        Returns:
            Query results, mutation count, and execution time in milliseconds.
        """
        try:
            statement = ExecuteSqlDTO(sql=sql).sql
        except PydanticValidationError as err:
            raise translate_pydantic_error(err, "Câu lệnh SQL không hợp lệ") from err

        started_at = perf_counter()
        result = SqlEditorRepository.execute_sql(
            physical_db_name,
            statement,
            db_user=db_user,
            db_password=db_password,
        )
        execution_time_ms = round((perf_counter() - started_at) * 1000, 2)

        if result["is_query"]:
            return _query_result(result, execution_time_ms)

        affected_rows = result["affected_rows"]
        _audit_sql_mutation(physical_db_name, statement, affected_rows, user_email)
        return {
            "is_query": False,
            "columns": [],
            "rows": [],
            "affected_rows": affected_rows,
            "execution_time_ms": execution_time_ms,
        }

    @staticmethod
    def get_table_data(
        physical_db_name: str,
        table_name: str,
        page: int = 1,
        page_size: int = 25,
        sort_by: Optional[str] = None,
        sort_order: str = "ASC",
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return a validated, paginated table page for the grid and JSON view.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Table whose rows are requested.
            page: One-based page number.
            page_size: Supported page size of 10, 25, or 50 rows.
            sort_by: Optional existing column to sort by.
            sort_order: Sort direction, ASC or DESC.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            Column metadata, JSON-safe rows, and pagination information.
        """
        try:
            query = TableDataQueryDTO(
                page=page,
                page_size=page_size,
                sort_by=sort_by,
                sort_order=sort_order,
            )
        except PydanticValidationError as err:
            raise translate_pydantic_error(err, "Tham số phân trang hoặc sắp xếp không hợp lệ") from err

        result = SqlEditorRepository.get_table_data(
            physical_db_name,
            _validate_identifier(table_name, "Tên bảng"),
            query.page,
            query.page_size,
            query.sort_by,
            query.sort_order,
            db_user=db_user,
            db_password=db_password,
        )
        result["columns"] = serialize_mysql_rows(result["columns"])
        result["rows"] = serialize_mysql_rows(result["rows"])
        return result

    @staticmethod
    def insert_row(
        physical_db_name: str,
        table_name: str,
        row_dict: Dict[str, Any],
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> int:
        """Insert a row and record an append-only audit event.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Target table.
            row_dict: Column values submitted by the user.
            user_email: Identity of the user performing the insert.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            The inserted row's MySQL auto-increment identifier.
        """
        try:
            dto = InsertRowDTO(row_data=row_dict)
        except PydanticValidationError as err:
            raise translate_pydantic_error(err, "Dữ liệu chèn không hợp lệ") from err
        safe_table = _validate_identifier(table_name, "Tên bảng")
        new_id = SqlEditorRepository.insert_row(
            physical_db_name,
            safe_table,
            dto.row_data,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.INSERT_ROW.value,
            user_email=user_email,
            target_type="table_row",
            target_id=f"{physical_db_name}.{safe_table}.{new_id}",
            details="Thêm dòng dữ liệu",
        )
        return new_id

    @staticmethod
    def update_row(
        physical_db_name: str,
        table_name: str,
        pk_col: str,
        pk_val: Any,
        update_dict: Dict[str, Any],
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> int:
        """Update a primary-key row and record an append-only audit event.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Target table.
            pk_col: Single-column primary key.
            pk_val: Value identifying the row.
            update_dict: Changed column values.
            user_email: Identity of the user performing the update.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            Number of rows affected by MySQL.
        """
        try:
            dto = UpdateRowDTO(pk_col=pk_col, pk_val=pk_val, update_data=update_dict)
        except PydanticValidationError as err:
            raise translate_pydantic_error(err, "Dữ liệu cập nhật không hợp lệ") from err
        safe_table = _validate_identifier(table_name, "Tên bảng")
        affected = SqlEditorRepository.update_row(
            physical_db_name,
            safe_table,
            dto.pk_col,
            dto.pk_val,
            dto.update_data,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.UPDATE_ROW.value,
            user_email=user_email,
            target_type="table_row",
            target_id=f"{physical_db_name}.{safe_table}.{dto.pk_col}={dto.pk_val}",
            details="Cập nhật dòng dữ liệu",
        )
        return affected

    @staticmethod
    def delete_row(
        physical_db_name: str,
        table_name: str,
        pk_col: str,
        pk_val: Any,
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> int:
        """Delete a primary-key row and record an append-only audit event.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Target table.
            pk_col: Single-column primary key.
            pk_val: Value identifying the row.
            user_email: Identity of the user performing the delete.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            Number of rows affected by MySQL.
        """
        try:
            dto = DeleteRowDTO(pk_col=pk_col, pk_val=pk_val)
        except PydanticValidationError as err:
            raise translate_pydantic_error(err, "Dữ liệu xóa không hợp lệ") from err
        safe_table = _validate_identifier(table_name, "Tên bảng")
        affected = SqlEditorRepository.delete_row(
            physical_db_name,
            safe_table,
            dto.pk_col,
            dto.pk_val,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.DELETE_ROW.value,
            user_email=user_email,
            target_type="table_row",
            target_id=f"{physical_db_name}.{safe_table}.{dto.pk_col}={dto.pk_val}",
            details="Xóa dòng dữ liệu",
        )
        return affected
