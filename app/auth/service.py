"""
Service xử lý toàn bộ logic nghiệp vụ Xác thực và Phân quyền (Auth & RBAC).
Tuân thủ: AR-02, AR-09 (Độc lập Framework HTTP), DC-02 (Docstring chuẩn), DC-03 (Mã BR), SE-02.
"""

from typing import Any, Dict, List, Optional
import bcrypt

from app.auth.repository import UserRepository
from app.shared.audit_repository import AuditRepository
from app.shared.constants import AuditAction, UserRole
from app.shared.exceptions import AuthenticationError, ConflictError, NotFoundError, RateLimitError
from app.shared.logger import app_logger

# SE-11: Theo dõi số lần đăng nhập sai theo IP/Email trong bộ nhớ
FAILED_LOGIN_ATTEMPTS: Dict[str, int] = {}
MAX_ALLOWED_FAILED_ATTEMPTS = 5


class AuthService:
    """Nghiệp vụ tài khoản, đăng ký, đăng nhập và phân quyền."""

    @staticmethod
    def register_user(email: str, password: str, role: str = UserRole.CUSTOMER.value) -> Dict[str, Any]:
        """
        Đăng ký tài khoản người dùng mới vào hệ thống.

        Tham số:
            email (str): Địa chỉ email của người dùng.
            password (str): Mật khẩu chưa mã hóa (plaintext).
            role (str): Vai trò trong hệ thống (customer hoặc admin).

        Trả về:
            Dict[str, Any]: Thông tin tài khoản người dùng vừa tạo (không kèm hash mật khẩu).

        Ngoại lệ có thể ném:
            ConflictError: Nếu email đã được đăng ký trước đó.
        """
        # BR-AUTH-01: Kiểm tra tính duy nhất của email trên toàn hệ thống
        existing_user = UserRepository.find_by_email(email)
        if existing_user:
            raise ConflictError(f"Email '{email}' đã được sử dụng. Vui lòng chọn email khác")

        # BR-AUTH-02: Băm mật khẩu bằng thuật toán Bcrypt có salt với cost 12 (SE-02)
        password_bytes = password.encode("utf-8")
        salt = bcrypt.gensalt(rounds=12)
        password_hash = bcrypt.hashpw(password_bytes, salt).decode("utf-8")

        new_user_id = UserRepository.create_user(
            email=email,
            password_hash=password_hash,
            role=role,
        )

        # SE-16: Ghi nhật ký đăng ký người dùng mới
        AuditRepository.create_log(
            action=AuditAction.USER_REGISTER.value,
            user_email=email,
            target_type="user",
            user_id=new_user_id,
            target_id=str(new_user_id),
            details="Người dùng đăng ký tài khoản mới thành công",
        )

        app_logger.info(f"Đăng ký người dùng thành công: UserID={new_user_id}, Email={email}, Role={role}")

        return {
            "id": new_user_id,
            "email": email,
            "role": role,
            "is_active": True,
        }

    @staticmethod
    def authenticate_user(email: str, password: str, ip_address: Optional[str] = None) -> Dict[str, Any]:
        """
        Xác thực đăng nhập tài khoản người dùng.

        Tham số:
            email (str): Email đăng nhập.
            password (str): Mật khẩu nhập vào.
            ip_address (str, optional): Địa chỉ IP của client gọi API.

        Trả về:
            Dict[str, Any]: Thông tin phiên đăng nhập an toàn của người dùng.

        Ngoại lệ có thể ném:
            RateLimitError: Nếu nhập sai quá 5 lần liên tiếp.
            AuthenticationError: Nếu sai tài khoản hoặc mật khẩu, hoặc tài khoản bị khóa.
        """
        lookup_key = f"{email}:{ip_address or '0.0.0.0'}"

        # SE-11: Kiểm tra khóa tạm sau N lần đăng nhập sai
        failed_count = FAILED_LOGIN_ATTEMPTS.get(lookup_key, 0)
        if failed_count >= MAX_ALLOWED_FAILED_ATTEMPTS:
            app_logger.warning(f"Chặn đăng nhập do vượt quá số lần thử: {lookup_key}")
            raise RateLimitError("Bạn đã đăng nhập sai quá 5 lần liên tiếp. Vui lòng thử lại sau")

        user = UserRepository.find_by_email(email)
        if not user:
            FAILED_LOGIN_ATTEMPTS[lookup_key] = failed_count + 1
            AuditRepository.create_log(
                action=AuditAction.USER_LOGIN_FAILED.value,
                user_email=email,
                target_type="user",
                details="Đăng nhập thất bại: Email không tồn tại",
                ip_address=ip_address,
            )
            raise AuthenticationError("Tài khoản hoặc mật khẩu không chính xác")

        # BR-AUTH-04: Kiểm tra trạng thái kích hoạt tài khoản
        if not user.get("is_active"):
            raise AuthenticationError("Tài khoản này đã bị khóa bởi Quản trị viên hệ thống")

        # BR-AUTH-03: So khớp mật khẩu với chuỗi hash bcrypt trong cơ sở dữ liệu
        is_password_valid = bcrypt.checkpw(
            password.encode("utf-8"),
            user["password_hash"].encode("utf-8"),
        )

        if not is_password_valid:
            FAILED_LOGIN_ATTEMPTS[lookup_key] = failed_count + 1
            AuditRepository.create_log(
                action=AuditAction.USER_LOGIN_FAILED.value,
                user_email=email,
                target_type="user",
                user_id=user["id"],
                details="Đăng nhập thất bại: Sai mật khẩu",
                ip_address=ip_address,
            )
            raise AuthenticationError("Tài khoản hoặc mật khẩu không chính xác")

        # Xóa bộ đếm sai khi đăng nhập thành công
        if lookup_key in FAILED_LOGIN_ATTEMPTS:
            del FAILED_LOGIN_ATTEMPTS[lookup_key]

        # SE-16: Ghi nhật ký đăng nhập thành công
        AuditRepository.create_log(
            action=AuditAction.USER_LOGIN.value,
            user_email=email,
            target_type="user",
            user_id=user["id"],
            target_id=str(user["id"]),
            details="Đăng nhập hệ thống thành công",
            ip_address=ip_address,
        )

        return {
            "id": user["id"],
            "email": user["email"],
            "role": user["role"],
        }

    @staticmethod
    def get_user_profile(user_id: int) -> Dict[str, Any]:
        """
        Lấy thông tin hồ sơ người dùng theo ID (SE-13: không lộ password_hash).

        Tham số:
            user_id (int): Mã định danh tài khoản.

        Trả về:
            Dict[str, Any]: Thông tin người dùng an toàn.
        """
        user = UserRepository.find_by_id(user_id)
        if not user:
            raise NotFoundError(f"Không tìm thấy tài khoản có ID={user_id}")
        return user

    @staticmethod
    def list_users() -> List[Dict[str, Any]]:
        """Lấy danh sách người dùng cho màn hình Admin."""
        return UserRepository.list_all_users()

    @staticmethod
    def toggle_user_status(user_id: int, is_active: bool, admin_email: str) -> bool:
        """
        Kích hoạt hoặc vô hiệu hóa tài khoản bởi Admin (SE-16).

        Tham số:
            user_id (int): ID tài khoản bị tác động.
            is_active (bool): Trạng thái mới.
            admin_email (str): Email của admin thực hiện.
        """
        user = UserRepository.find_by_id(user_id)
        if not user:
            raise NotFoundError(f"Không tìm thấy tài khoản có ID={user_id}")

        success = UserRepository.update_active_status(user_id, is_active)
        if success:
            action_desc = "Kích hoạt tài khoản" if is_active else "Vô hiệu hóa tài khoản"
            AuditRepository.create_log(
                action=AuditAction.TOGGLE_USER_STATUS.value,
                user_email=admin_email,
                target_type="user",
                target_id=str(user_id),
                details=f"{action_desc} ({user['email']})",
            )
        return success
