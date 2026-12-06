"""HTTP endpoints for table listing and schema changes."""

from typing import Any, Dict, Type, TypeVar

from flask import Blueprint, jsonify, request, session
from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.database_workspace.service import DatabaseWorkspaceService
from app.shared.constants import HttpStatus
from app.shared.decorators import login_required
from app.shared.exceptions import ValidationError
from app.shared.validation import translate_pydantic_error
from app.table_manager.dto import AddColumnDTO, CreateTableDTO, ModifyColumnDTO, RenameTableDTO
from app.table_manager.service import TableManagerService

table_bp = Blueprint("tables", __name__)
DtoType = TypeVar("DtoType", bound=BaseModel)


def _parse_payload(dto_type: Type[DtoType], message: str) -> DtoType:
    """Validate a JSON request body and convert Pydantic issues to API errors."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValidationError(message, details=[{"field": "body", "issue": "Yêu cầu phải là JSON object"}])
    try:
        return dto_type.model_validate(payload)
    except PydanticValidationError as err:
        raise translate_pydantic_error(err, message) from err


def _get_verified_database(database_id: int) -> Dict[str, Any]:
    """Check record-level access before operating on a physical database."""
    return DatabaseWorkspaceService.get_database_by_id(
        db_id=database_id,
        user_id=session["user_id"],
        user_role=session.get("user_role", ""),
    )


@table_bp.route("/api/v1/databases/<int:db_id>/tables", methods=["GET"])
@login_required
def api_list_tables(db_id: int):
    """List tables in a verified database."""
    database = _get_verified_database(db_id)
    tables = TableManagerService.list_tables(
        database["physical_db_name"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return jsonify({"data": tables, "total": len(tables)}), HttpStatus.OK.value


@table_bp.route("/api/v1/databases/<int:db_id>/tables", methods=["POST"])
@login_required
def api_create_table(db_id: int):
    """Create a table from validated column definitions."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(CreateTableDTO, "Dữ liệu tạo bảng không hợp lệ")
    TableManagerService.create_table(
        physical_db_name=database["physical_db_name"],
        table_name=dto.table_name,
        columns=[column.model_dump() for column in dto.columns],
        user_email=session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"message": f"Tạo bảng '{dto.table_name}' thành công"}}),
        HttpStatus.CREATED.value,
    )


@table_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>/schema", methods=["GET"])
@login_required
def api_describe_table(db_id: int, table_name: str):
    """Return detailed column metadata for a verified table."""
    database = _get_verified_database(db_id)
    schema = TableManagerService.describe_table(
        database["physical_db_name"],
        table_name,
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return jsonify({"data": schema}), HttpStatus.OK.value


@table_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>", methods=["DELETE"])
@login_required
def api_drop_table(db_id: int, table_name: str):
    """Drop a table after verifying the caller owns the database."""
    database = _get_verified_database(db_id)
    TableManagerService.drop_table(
        database["physical_db_name"],
        table_name,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return jsonify({"data": {"message": f"Đã xóa bảng '{table_name}' thành công"}}), HttpStatus.OK.value


@table_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>/rename", methods=["POST"])
@login_required
def api_rename_table(db_id: int, table_name: str):
    """Rename a table from a validated request body."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(RenameTableDTO, "Tên bảng mới không hợp lệ")
    TableManagerService.rename_table(
        database["physical_db_name"],
        table_name,
        dto.new_table_name,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"message": f"Đã đổi tên bảng thành '{dto.new_table_name}'"}}),
        HttpStatus.OK.value,
    )


@table_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>/columns", methods=["POST"])
@login_required
def api_add_column(db_id: int, table_name: str):
    """Add a validated column to a table."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(AddColumnDTO, "Dữ liệu cột không hợp lệ")
    TableManagerService.add_column(
        database["physical_db_name"],
        table_name,
        dto.column_name,
        dto.data_type,
        dto.is_nullable,
        dto.default_value,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"message": f"Đã thêm cột '{dto.column_name}' thành công"}}),
        HttpStatus.CREATED.value,
    )


@table_bp.route(
    "/api/v1/databases/<int:db_id>/tables/<table_name>/columns/<column_name>",
    methods=["PUT"],
)
@login_required
def api_modify_column(db_id: int, table_name: str, column_name: str):
    """Update a column's data type and nullability."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(ModifyColumnDTO, "Dữ liệu sửa cột không hợp lệ")
    TableManagerService.modify_column(
        database["physical_db_name"],
        table_name,
        column_name,
        dto.new_data_type,
        dto.is_nullable,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"message": f"Đã cập nhật kiểu dữ liệu cột '{column_name}'"}}),
        HttpStatus.OK.value,
    )


@table_bp.route(
    "/api/v1/databases/<int:db_id>/tables/<table_name>/columns/<column_name>",
    methods=["DELETE"],
)
@login_required
def api_drop_column(db_id: int, table_name: str, column_name: str):
    """Drop a column from a verified table."""
    database = _get_verified_database(db_id)
    TableManagerService.drop_column(
        database["physical_db_name"],
        table_name,
        column_name,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"message": f"Đã xóa cột '{column_name}' thành công"}}),
        HttpStatus.OK.value,
    )
