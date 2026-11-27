-- Script khởi tạo CSDL cho PC Resource Monitor

CREATE DATABASE IF NOT EXISTS pc_monitor CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE pc_monitor;

CREATE TABLE IF NOT EXISTS pc_metrics (
    id INT AUTO_INCREMENT PRIMARY KEY,
    pc_name VARCHAR(50) NOT NULL,
    cpu_percent FLOAT NOT NULL,
    ram_percent FLOAT NOT NULL,
    disk_percent FLOAT NOT NULL,
    logged_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_pc_name (pc_name),
    INDEX idx_logged_at (logged_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
