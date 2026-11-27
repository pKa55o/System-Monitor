import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Cấu hình mạng (TCP Socket & UDP Auto-Discovery)
SERVER_BIND_HOST = "0.0.0.0"
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 9999
DISCOVERY_PORT = 9998
BUFFER_SIZE = 4096
CLIENT_TIMEOUT_SECONDS = 6.0

# Cấu hình MySQL
DB_CONFIG = {
    "host": "127.0.0.1",
    "user": "root",
    "password": "",
    "database": "pc_monitor",
    "port": 3306,
    "autocommit": True,
}

# Đường dẫn MySQL Portable và SQLite dự phòng
PORTABLE_MYSQL_DIR = os.path.join(BASE_DIR, "mysql")
SQLITE_DB_PATH = os.path.join(BASE_DIR, "database", "pc_monitor.db")

# Tần suất gửi/làm mới và ngưỡng cảnh báo
CLIENT_SEND_INTERVAL = 1.0
GUI_REFRESH_INTERVAL = 1000
OVERLOAD_THRESHOLD = 80.0
HISTORY_LIMIT = 60
