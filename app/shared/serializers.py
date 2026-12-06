"""
Bộ chuyển đổi kiểu dữ liệu MySQL (Date, Datetime, Decimal, Bytes) sang JSON an toàn.
Tuân thủ: LC-01, LC-02 (Chuẩn ISO 8601), chống lỗi TypeError: Object is not JSON serializable.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Union


def serialize_mysql_value(value: Any) -> Any:
    """Chuyển đổi một giá trị đơn lẻ từ MySQL sang kiểu tương thích JSON chuẩn."""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        # Trả về int nếu là số nguyên, float nếu có phần thập phân
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, (bytes, bytearray)):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return value.hex()
    return value


def serialize_mysql_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Chuyển đổi một dòng dữ liệu từ MySQL DictCursor sang Dict an toàn cho JSON."""
    if not isinstance(row, dict):
        return row
    return {column: serialize_mysql_value(val) for column, val in row.items()}


def serialize_mysql_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Chuyển đổi danh sách các dòng dữ liệu MySQL sang danh sách an toàn cho JSON."""
    if not rows:
        return []
    return [serialize_mysql_row(row) for row in rows]
