-- ====================================================================
-- SCHEMA KHỞI TẠO CƠ SỞ DỮ LIỆU QUẢN TRỊ HỆ THỐNG CLOUD MYSQL DBaaS
-- Tuân thủ: DB-01, DB-02, DB-03, DB-04, DB-05, SE-16
-- ====================================================================

CREATE DATABASE IF NOT EXISTS `cloud_dbaas_system`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `cloud_dbaas_system`;

-- Bảng tài khoản người dùng và quản trị viên
CREATE TABLE IF NOT EXISTS `users` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `email` VARCHAR(191) NOT NULL UNIQUE,
  `password_hash` VARCHAR(255) NOT NULL,
  `role` ENUM('customer', 'admin') NOT NULL DEFAULT 'customer',
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX `idx_users_role` (`role`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Bảng lưu trữ metadata của các CSDL khách hàng được cấp phát
CREATE TABLE IF NOT EXISTS `user_databases` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `owner_id` INT NOT NULL,
  `owner_email` VARCHAR(191) NOT NULL,
  `display_name` VARCHAR(100) NOT NULL,
  `physical_db_name` VARCHAR(120) NOT NULL UNIQUE,
  `db_username` VARCHAR(64) NOT NULL,
  `db_password` VARCHAR(64) NOT NULL,
  `connection_string` TEXT NOT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX `idx_user_databases_owner` (`owner_id`),
  CONSTRAINT `fk_user_databases_owner`
    FOREIGN KEY (`owner_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Bảng nhật ký thao tác kiểm toán (Audit Logs) theo yêu cầu SE-16
CREATE TABLE IF NOT EXISTS `audit_logs` (
  `id` INT AUTO_INCREMENT PRIMARY KEY,
  `user_id` INT NULL,
  `user_email` VARCHAR(191) NOT NULL,
  `action` VARCHAR(50) NOT NULL,
  `target_type` VARCHAR(50) NOT NULL,
  `target_id` VARCHAR(120) NULL,
  `details` TEXT NULL,
  `ip_address` VARCHAR(45) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX `idx_audit_logs_user` (`user_id`),
  INDEX `idx_audit_logs_action` (`action`),
  INDEX `idx_audit_logs_created_at` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
