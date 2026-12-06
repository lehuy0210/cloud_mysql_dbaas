"""
Service xử lý nghiệp vụ Cấp phát CSDL MySQL trên Server 1 (Cloud MySQL Provisioning).
Tuân thủ: AR-02, AR-09, DC-02, DC-03, SE-05, SE-06 (Chống IDOR), SE-16 (Ghi Audit log).
"""

import os
import random
import re
import secrets
import string
from typing import Any, Dict, List

import pymysql

from app.config import Config
from app.database_workspace.repository import DatabaseMetaRepository
from app.shared.audit_repository import AuditRepository
from app.shared.constants import AuditAction, UserRole
from app.shared.exceptions import ConflictError, DatabaseOperationError, ForbiddenError, NotFoundError
from app.shared.logger import app_logger
from app.shared.mysql_connection import get_db_connection


class DatabaseWorkspaceService:
    """Nghiệp vụ khởi tạo, cấu hình, cấp quyền và quản lý CSDL MySQL trên Server 1."""

    @staticmethod
    def _generate_random_password(length: int = 14) -> str:
        """Sinh mật khẩu ngẫu nhiên an toàn gồm chữ hoa, chữ thường và chữ số."""
        alphabet = string.ascii_letters + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(length))

    @staticmethod
    def create_database(owner_id: int, owner_email: str, display_name: str) -> Dict[str, Any]:
        """
        Cấp phát CSDL MySQL vật lý trên Server 1 kèm MySQL User cô lập.

        Tham số:
            owner_id (int): Mã người dùng sở hữu.
            owner_email (str): Email người dùng sở hữu.
            display_name (str): Tên CSDL hiển thị do người dùng đặt.

        Trả về:
            Dict[str, Any]: Thông tin CSDL được tạo kèm chuỗi kết nối và thông số truy cập.

        Ngoại lệ:
            ConflictError: Nếu tên CSDL vật lý đã tồn tại trên Server 1.
            DatabaseOperationError: Nếu thực thi DDL trên Server 1 thất bại.
        """
        # BR-DB-01: Làm sạch tên CSDL hiển thị và sinh tên vật lý chuẩn
        clean_name = re.sub(r"[^a-zA-Z0-9_]", "", display_name.strip().lower())
        physical_db_name = f"db_{owner_id}_{clean_name}"

        # BR-DB-02: Kiểm tra trùng lặp CSDL vật lý
        existing_meta = DatabaseMetaRepository.find_by_physical_name(physical_db_name)
        if existing_meta:
            raise ConflictError(f"Cơ sở dữ liệu '{display_name}' của bạn đã tồn tại trên hệ thống")

        # BR-DB-03: Sinh tài khoản MySQL User độc lập và mật khẩu an toàn
        hex_suffix = secrets.token_hex(3)
        db_username = f"usr_{clean_name[:8]}_{hex_suffix}"
        db_password = DatabaseWorkspaceService._generate_random_password(14)

        # BR-DB-04: Kết nối Server 1 để thực thi câu lệnh DDL cấp phát CSDL và User
        server1_conn = get_db_connection(db_name=None, connection_role="data")
        try:
            with server1_conn.cursor() as cursor:
                # 1. Tạo database vật lý với bảng mã utf8mb4
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{physical_db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                )

                # 2. Tạo bảng mẫu chào mừng để người dùng có sẵn dữ liệu trải nghiệm
                cursor.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS `{physical_db_name}`.`welcome_notes` (
                        `id` INT AUTO_INCREMENT PRIMARY KEY,
                        `title` VARCHAR(255) NOT NULL,
                        `content` TEXT,
                        `created_at` DATETIME DEFAULT CURRENT_TIMESTAMP
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
                    """
                )
                cursor.execute(
                    f"""
                    INSERT INTO `{physical_db_name}`.`welcome_notes` (`title`, `content`)
                    VALUES ('Chào mừng đến với Cloud MySQL DBaaS',
                            'CSDL MySQL của bạn đã sẵn sàng trên máy chủ AWS EC2.');
                    """
                )

                # 3. Tạo MySQL User riêng biệt và chỉ cấp quyền thao tác trên đúng CSDL này
                cursor.execute(
                    f"CREATE USER IF NOT EXISTS '{db_username}'@'%%' IDENTIFIED BY %s;",
                    (db_password,),
                )
                cursor.execute(
                    f"GRANT ALL PRIVILEGES ON `{physical_db_name}`.* TO '{db_username}'@'%';"
                )
                cursor.execute("FLUSH PRIVILEGES;")
        except pymysql.MySQLError as err:
            app_logger.error(f"Lỗi thực thi DDL cấp phát CSDL trên Server 1: {err}")
            raise DatabaseOperationError(f"Lỗi cấp phát trên máy chủ MySQL Server 1: {err}")
        finally:
            server1_conn.close()

        # BR-DB-05: Sinh chuỗi URI kết nối chuẩn MySQL và JDBC
        connection_string = (
            f"mysql://{db_username}:{db_password}@{Config.MYSQL_HOST}:{Config.MYSQL_PORT}/{physical_db_name}"
        )
        jdbc_uri = (
            f"jdbc:mysql://{Config.MYSQL_HOST}:{Config.MYSQL_PORT}/{physical_db_name}?useSSL=false"
        )

        # Lưu thông tin metadata vào CSDL quản trị
        new_db_id = DatabaseMetaRepository.create_database_record(
            owner_id=owner_id,
            owner_email=owner_email,
            display_name=display_name,
            physical_db_name=physical_db_name,
            db_username=db_username,
            db_password=db_password,
            connection_string=connection_string,
        )

        # SE-16: Ghi nhật ký thao tác tạo CSDL
        AuditRepository.create_log(
            action=AuditAction.CREATE_DATABASE.value,
            user_email=owner_email,
            target_type="database",
            user_id=owner_id,
            target_id=physical_db_name,
            details=f"Cấp phát thành công CSDL {physical_db_name} với User={db_username}",
        )

        app_logger.info(f"Cấp phát CSDL thành công: ID={new_db_id}, PhysicalDB={physical_db_name}")

        return {
            "id": new_db_id,
            "owner_id": owner_id,
            "owner_email": owner_email,
            "display_name": display_name,
            "physical_db_name": physical_db_name,
            "db_username": db_username,
            "db_password": db_password,
            "connection_string": connection_string,
            "jdbc_uri": jdbc_uri,
            "host": Config.MYSQL_HOST,
            "port": Config.MYSQL_PORT,
        }

    @staticmethod
    def list_databases(user_id: int, user_role: str) -> List[Dict[str, Any]]:
        """
        Lấy danh sách CSDL theo vai trò và quyền sở hữu (SE-06 IDOR protection).
        - Admin: Xem toàn bộ các CSDL trên hệ thống.
        - Customer: Chỉ xem các CSDL do chính mình tạo ra.
        """
        if user_role == UserRole.ADMIN.value:
            databases = DatabaseMetaRepository.list_all()
        else:
            databases = DatabaseMetaRepository.list_by_owner_id(user_id)

        # Bổ sung thông tin host, port và jdbc_uri cho từng database
        for item in databases:
            item["host"] = Config.MYSQL_HOST
            item["port"] = Config.MYSQL_PORT
            item["jdbc_uri"] = (
                f"jdbc:mysql://{Config.MYSQL_HOST}:{Config.MYSQL_PORT}/{item['physical_db_name']}?useSSL=false"
            )

        return databases

    @staticmethod
    def get_database_by_id(db_id: int, user_id: int, user_role: str) -> Dict[str, Any]:
        """
        Lấy chi tiết một CSDL và kiểm tra quyền sở hữu (SE-06: Chống IDOR).
        """
        database = DatabaseMetaRepository.find_by_id(db_id)
        if not database:
            raise NotFoundError(f"Không tìm thấy cơ sở dữ liệu có ID={db_id}")

        # BR-DB-06: Kiểm tra quyền sở hữu hoặc quyền Quản trị viên
        if user_role != UserRole.ADMIN.value and database["owner_id"] != user_id:
            raise ForbiddenError("Bạn không có quyền truy cập cơ sở dữ liệu này")

        database["host"] = Config.MYSQL_HOST
        database["port"] = Config.MYSQL_PORT
        database["jdbc_uri"] = (
            f"jdbc:mysql://{Config.MYSQL_HOST}:{Config.MYSQL_PORT}/{database['physical_db_name']}?useSSL=false"
        )
        return database

    @staticmethod
    def delete_database(db_id: int, user_id: int, user_role: str, user_email: str) -> bool:
        """
        Xóa CSDL vật lý trên Server 1 và xóa bản ghi metadata (SE-06, SE-16).
        """
        database = DatabaseWorkspaceService.get_database_by_id(db_id, user_id, user_role)
        physical_db_name = database["physical_db_name"]
        db_username = database["db_username"]

        # BR-DB-07: Kết nối Server 1 để DROP DATABASE và DROP USER
        server1_conn = get_db_connection(db_name=None, connection_role="data")
        try:
            with server1_conn.cursor() as cursor:
                cursor.execute(f"DROP DATABASE IF EXISTS `{physical_db_name}`;")
                cursor.execute(f"DROP USER IF EXISTS '{db_username}'@'%';")
                cursor.execute("FLUSH PRIVILEGES;")
        except pymysql.MySQLError as err:
            app_logger.error(f"Lỗi khi xóa CSDL vật lý trên Server 1: {err}")
            raise DatabaseOperationError(f"Không thể xóa CSDL trên Server 1: {err}")
        finally:
            server1_conn.close()

        # Xóa metadata trong CSDL quản trị
        DatabaseMetaRepository.delete_database_record(db_id)

        # SE-16: Ghi nhật ký thao tác xóa CSDL
        action = (
            AuditAction.ADMIN_FORCE_DELETE_DB.value
            if user_role == UserRole.ADMIN.value and database["owner_id"] != user_id
            else AuditAction.DELETE_DATABASE.value
        )
        AuditRepository.create_log(
            action=action,
            user_email=user_email,
            target_type="database",
            user_id=user_id,
            target_id=physical_db_name,
            details=f"Xóa hoàn toàn CSDL {physical_db_name} và thu hồi User={db_username}",
        )

        app_logger.info(f"Đã xóa hoàn toàn CSDL: {physical_db_name} bởi {user_email}")
        return True
