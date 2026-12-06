"""HTTP endpoints for SQL execution and table-grid data operations."""

from typing import Any, Dict, Type, TypeVar

from flask import Blueprint, jsonify, request, session
from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.database_workspace.service import DatabaseWorkspaceService
from app.shared.constants import HttpStatus
from app.shared.decorators import login_required
from app.shared.exceptions import ValidationError
from app.shared.validation import translate_pydantic_error
from app.sql_editor.dto import DeleteRowDTO, ExecuteSqlDTO, InsertRowDTO, TableDataQueryDTO, UpdateRowDTO
from app.sql_editor.service import SqlEditorService

sql_bp = Blueprint("sql_editor", __name__)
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


@sql_bp.route("/api/v1/databases/<int:db_id>/sql/execute", methods=["POST"])
@login_required
def api_execute_sql(db_id: int):
    """Execute a SQL statement on a verified database."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(ExecuteSqlDTO, "Câu lệnh SQL không hợp lệ")
    result = SqlEditorService.execute_sql(
        database["physical_db_name"],
        dto.sql,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return jsonify({"data": result}), HttpStatus.OK.value


@sql_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>/data", methods=["GET"])
@login_required
def api_get_table_data(db_id: int, table_name: str):
    """Return one validated page of table data and metadata."""
    database = _get_verified_database(db_id)
    try:
        query = TableDataQueryDTO.model_validate(request.args.to_dict())
    except PydanticValidationError as err:
        raise translate_pydantic_error(err, "Tham số phân trang hoặc sắp xếp không hợp lệ") from err
    data = SqlEditorService.get_table_data(
        database["physical_db_name"],
        table_name,
        query.page,
        query.page_size,
        query.sort_by,
        query.sort_order,
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return jsonify(data), HttpStatus.OK.value


@sql_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>/rows", methods=["POST"])
@login_required
def api_insert_row(db_id: int, table_name: str):
    """Insert a row into a verified table."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(InsertRowDTO, "Dữ liệu chèn không hợp lệ")
    new_id = SqlEditorService.insert_row(
        database["physical_db_name"],
        table_name,
        dto.row_data,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"id": new_id, "message": "Thêm dòng dữ liệu thành công"}}),
        HttpStatus.CREATED.value,
    )


@sql_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>/rows", methods=["PUT"])
@login_required
def api_update_row(db_id: int, table_name: str):
    """Update one row identified by its primary key."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(UpdateRowDTO, "Dữ liệu cập nhật không hợp lệ")
    affected = SqlEditorService.update_row(
        database["physical_db_name"],
        table_name,
        dto.pk_col,
        dto.pk_val,
        dto.update_data,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"affected": affected, "message": "Cập nhật dữ liệu thành công"}}),
        HttpStatus.OK.value,
    )


@sql_bp.route("/api/v1/databases/<int:db_id>/tables/<table_name>/rows", methods=["DELETE"])
@login_required
def api_delete_row(db_id: int, table_name: str):
    """Delete one row identified by its primary key."""
    database = _get_verified_database(db_id)
    dto = _parse_payload(DeleteRowDTO, "Dữ liệu xóa không hợp lệ")
    affected = SqlEditorService.delete_row(
        database["physical_db_name"],
        table_name,
        dto.pk_col,
        dto.pk_val,
        session["user_email"],
        db_user=database.get("db_username"),
        db_password=database.get("db_password"),
    )
    return (
        jsonify({"data": {"affected": affected, "message": "Xóa dữ liệu thành công"}}),
        HttpStatus.OK.value,
    )
