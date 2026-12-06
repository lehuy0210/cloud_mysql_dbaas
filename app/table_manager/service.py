"""Business rules for listing tables and changing MySQL schemas."""

from typing import Any, Dict, List, Optional, TypeVar

from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.shared.audit_repository import AuditRepository
from app.shared.constants import AuditAction
from app.shared.exceptions import ValidationError
from app.shared.serializers import serialize_mysql_rows
from app.shared.validation import translate_pydantic_error
from app.table_manager.dto import (
    AddColumnDTO,
    CreateTableDTO,
    ModifyColumnDTO,
    RenameTableDTO,
    sanitize_identifier,
)
from app.table_manager.repository import TableManagerRepository

DtoType = TypeVar("DtoType", bound=BaseModel)


def _validate_identifier(value: str, label: str) -> str:
    """Translate invalid SQL identifiers into a client-safe validation error."""
    try:
        return sanitize_identifier(value, label)
    except ValueError as err:
        raise ValidationError(str(err)) from err


def _validate_dto(dto_type: type[DtoType], payload: Dict[str, Any], message: str) -> DtoType:
    """Translate DTO validation failures into the application's error format."""
    try:
        return dto_type.model_validate(payload)
    except PydanticValidationError as err:
        raise translate_pydantic_error(err, message) from err


class TableManagerService:
    """Validate schema operations, delegate persistence, and record audit events."""

    @staticmethod
    def list_tables(
        physical_db_name: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List tables and metadata in a user's database.

        Args:
            physical_db_name: Physical MySQL database name.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            JSON-safe table metadata.
        """
        return serialize_mysql_rows(
            TableManagerRepository.list_tables(physical_db_name, db_user=db_user, db_password=db_password)
        )

    @staticmethod
    def describe_table(
        physical_db_name: str,
        table_name: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Return the DESCRIBE schema for a table.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Table whose schema is requested.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            JSON-safe column metadata.
        Raises:
            NotFoundError: If the table does not exist.
        """
        safe_table = _validate_identifier(table_name, "Tên bảng")
        rows = TableManagerRepository.describe_table(
            physical_db_name, safe_table, db_user=db_user, db_password=db_password
        )
        return serialize_mysql_rows(rows)

    @staticmethod
    def create_table(
        physical_db_name: str,
        table_name: str,
        columns: List[Dict[str, Any]],
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> bool:
        """Create a table and audit the schema change.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: New table name.
            columns: Additional validated columns.
            user_email: Identity of the user performing the change.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            True when the table is created.
        """
        dto = _validate_dto(
            CreateTableDTO,
            {"table_name": table_name, "columns": columns},
            "Dữ liệu tạo bảng không hợp lệ",
        )
        column_definitions = [column.model_dump() for column in dto.columns]
        TableManagerRepository.create_table(
            physical_db_name,
            dto.table_name,
            column_definitions,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.CREATE_TABLE.value,
            user_email=user_email,
            target_type="table",
            target_id=f"{physical_db_name}.{dto.table_name}",
            details=f"Tạo bảng với {len(column_definitions)} cột tùy chọn",
        )
        return True

    @staticmethod
    def drop_table(
        physical_db_name: str,
        table_name: str,
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> bool:
        """Drop a table and audit the schema change.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Table to drop.
            user_email: Identity of the user performing the change.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            True when the request completes.
        """
        safe_table = _validate_identifier(table_name, "Tên bảng")
        TableManagerRepository.drop_table(
            physical_db_name, safe_table, db_user=db_user, db_password=db_password
        )
        AuditRepository.create_log(
            action=AuditAction.DROP_TABLE.value,
            user_email=user_email,
            target_type="table",
            target_id=f"{physical_db_name}.{safe_table}",
            details="Xóa bảng",
        )
        return True

    @staticmethod
    def rename_table(
        physical_db_name: str,
        old_name: str,
        new_name: str,
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> bool:
        """Rename a table and audit the schema change.

        Args:
            physical_db_name: Physical MySQL database name.
            old_name: Current table name.
            new_name: New table name.
            user_email: Identity of the user performing the change.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            True when the table is renamed.
        """
        safe_old_name = _validate_identifier(old_name, "Tên bảng cũ")
        dto = _validate_dto(
            RenameTableDTO,
            {"new_table_name": new_name},
            "Tên bảng mới không hợp lệ",
        )
        if safe_old_name == dto.new_table_name:
            raise ValidationError("Tên bảng mới phải khác tên hiện tại")
        TableManagerRepository.rename_table(
            physical_db_name,
            safe_old_name,
            dto.new_table_name,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.RENAME_TABLE.value,
            user_email=user_email,
            target_type="table",
            target_id=f"{physical_db_name}.{dto.new_table_name}",
            details=f"Đổi tên bảng từ {safe_old_name} sang {dto.new_table_name}",
        )
        return True

    @staticmethod
    def add_column(
        physical_db_name: str,
        table_name: str,
        column_name: str,
        data_type: str,
        is_nullable: bool,
        default_val: Optional[str],
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> bool:
        """Add a column and audit the schema change.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Target table.
            column_name: New column name.
            data_type: Whitelisted MySQL data type.
            is_nullable: Whether the new column may contain NULL.
            default_val: Optional default value.
            user_email: Identity of the user performing the change.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            True when the column is added.
        """
        safe_table = _validate_identifier(table_name, "Tên bảng")
        dto = _validate_dto(
            AddColumnDTO,
            {
                "column_name": column_name,
                "data_type": data_type,
                "is_nullable": is_nullable,
                "default_value": default_val,
            },
            "Dữ liệu cột không hợp lệ",
        )
        TableManagerRepository.add_column(
            physical_db_name,
            safe_table,
            dto.column_name,
            dto.data_type,
            dto.is_nullable,
            dto.default_value,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.ADD_COLUMN.value,
            user_email=user_email,
            target_type="column",
            target_id=f"{physical_db_name}.{safe_table}.{dto.column_name}",
            details=f"Thêm cột kiểu {dto.data_type}",
        )
        return True

    @staticmethod
    def modify_column(
        physical_db_name: str,
        table_name: str,
        column_name: str,
        new_data_type: str,
        is_nullable: bool,
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> bool:
        """Modify a column's type and nullability, then audit the change.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Target table.
            column_name: Column to modify.
            new_data_type: Whitelisted replacement MySQL type.
            is_nullable: Whether the column may contain NULL.
            user_email: Identity of the user performing the change.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            True when the column is modified.
        """
        safe_table = _validate_identifier(table_name, "Tên bảng")
        safe_column = _validate_identifier(column_name, "Tên cột")
        dto = _validate_dto(
            ModifyColumnDTO,
            {"new_data_type": new_data_type, "is_nullable": is_nullable},
            "Dữ liệu sửa cột không hợp lệ",
        )
        TableManagerRepository.modify_column(
            physical_db_name,
            safe_table,
            safe_column,
            dto.new_data_type,
            dto.is_nullable,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.MODIFY_COLUMN.value,
            user_email=user_email,
            target_type="column",
            target_id=f"{physical_db_name}.{safe_table}.{safe_column}",
            details=f"Đổi kiểu cột thành {dto.new_data_type}",
        )
        return True

    @staticmethod
    def drop_column(
        physical_db_name: str,
        table_name: str,
        column_name: str,
        user_email: str,
        db_user: Optional[str] = None,
        db_password: Optional[str] = None,
    ) -> bool:
        """Drop a column and audit the schema change.

        Args:
            physical_db_name: Physical MySQL database name.
            table_name: Target table.
            column_name: Column to drop.
            user_email: Identity of the user performing the change.
            db_user: Optional MySQL username to connect as.
            db_password: Optional MySQL password for db_user.
        Returns:
            True when the column is dropped.
        """
        safe_table = _validate_identifier(table_name, "Tên bảng")
        safe_column = _validate_identifier(column_name, "Tên cột")
        TableManagerRepository.drop_column(
            physical_db_name,
            safe_table,
            safe_column,
            db_user=db_user,
            db_password=db_password,
        )
        AuditRepository.create_log(
            action=AuditAction.DROP_COLUMN.value,
            user_email=user_email,
            target_type="column",
            target_id=f"{physical_db_name}.{safe_table}.{safe_column}",
            details="Xóa cột khỏi bảng",
        )
        return True
