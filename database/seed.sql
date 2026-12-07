-- ====================================================================
-- DỮ LIỆU MẪU KHỞI TẠO HỆ THỐNG CLOUD MYSQL DBaaS (SEED DATA)
-- Tuân thủ: DB-02, DP-05, SE-02, TC-14 (Không dùng thông tin cá nhân thật)
-- Mật khẩu tài khoản demo:
-- 1. admin@dbaas.com / Admin@123 (Role: admin)
-- 2. customer@example.com / Customer@123 (Role: customer)
-- ====================================================================

USE `cloud_dbaas_system`;

-- Xóa dữ liệu cũ nếu chạy lại seed
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE `audit_logs`;
TRUNCATE TABLE `user_databases`;
TRUNCATE TABLE `users`;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. Nạp tài khoản quản trị viên và khách hàng mẫu
-- Mật khẩu mặc định:
--   admin@dbaas.com -> Admin@123
--   customer@example.com -> Customer@123
INSERT INTO `users` (`id`, `email`, `password_hash`, `role`, `is_active`, `created_at`)
VALUES
  (1, 'admin@dbaas.com', '$2b$12$.y38ac9I7KXnq1Z8vM2FXuwieLYI9R98J.PsQt8ThCsxXSLITET2.', 'admin', 1, '2026-08-10 08:00:00'),
  (2, 'customer@example.com', '$2b$12$N0FldJX8ekm3WFfZpjRsjOhCQiZNKisj01W2XPeecCQAHHrRPE4ki', 'customer', 1, '2026-08-10 08:30:00');

-- 2. Nạp dữ liệu CSDL mẫu đã cấp phát cho customer
INSERT INTO `user_databases` (`id`, `owner_id`, `owner_email`, `display_name`, `physical_db_name`, `db_username`, `db_password`, `connection_string`, `created_at`)
VALUES
  (1, 2, 'customer@example.com', 'ecommerce_demo', 'db_2_ecommerce_demo', 'usr_ecom_7f3a', 'PassSec2026!aX', 'mysql://usr_ecom_7f3a:PassSec2026!aX@127.0.0.1:3306/db_2_ecommerce_demo', '2026-08-10 09:00:00');

-- 3. Nạp nhật ký kiểm toán mẫu
INSERT INTO `audit_logs` (`user_id`, `user_email`, `action`, `target_type`, `target_id`, `details`, `ip_address`, `created_at`)
VALUES
  (2, 'customer@example.com', 'CREATE_DATABASE', 'database', 'db_2_ecommerce_demo', 'Khách hàng khởi tạo database demo ecommerce_demo', '127.0.0.1', '2026-08-10 09:00:00');
