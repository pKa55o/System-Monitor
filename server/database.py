import os
import socket
import sqlite3
import subprocess
import threading
import time
from datetime import datetime
import pandas as pd
import config

try:
    import pymysql
    import pymysql.cursors
    HAS_PYMYSQL = True
except ImportError:
    HAS_PYMYSQL = False


class DatabaseManager:
    """
    Quản lý kết nối và truy vấn CSDL MySQL (tự động bật MySQL Portable nếu có,
    dùng kết nối bền vững kèm threading.Lock và tự fallback sang SQLite nếu lỗi).
    """

    def __init__(self, db_config: dict = None):
        self.config = db_config or config.DB_CONFIG
        self.sqlite_path = config.SQLITE_DB_PATH
        self.portable_mysql_dir = config.PORTABLE_MYSQL_DIR
        self.mysql_proc = None
        self.use_mysql = False
        self.lock = threading.Lock()
        self._mysql_conn = None
        self._sqlite_conn = None

    @property
    def backend_name(self) -> str:
        if self.use_mysql:
            return f"MySQL ({self.config['host']}:{self.config['port']}/{self.config['database']})"
        return f"SQLite ({os.path.basename(self.sqlite_path)})"

    def _is_port_open(self, host: str, port: int) -> bool:
        """Kiểm tra xem cổng MySQL (3306) đã mở chưa"""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1.0)
            return s.connect_ex((host, port)) == 0

    def start_portable_mysql_if_needed(self) -> bool:
        """Tự động bật MySQL Portable trong thư mục final/mysql nếu cổng 3306 chưa chạy"""
        host = self.config["host"]
        port = int(self.config["port"])

        if self._is_port_open(host, port):
            print(f"[Database] Phát hiện dịch vụ MySQL đang chạy sẵn tại {host}:{port}.")
            return True

        mysqld_exe = os.path.join(self.portable_mysql_dir, "bin", "mysqld.exe")
        install_db_exe = os.path.join(self.portable_mysql_dir, "bin", "mysql_install_db.exe")
        data_dir = os.path.join(self.portable_mysql_dir, "data")

        if not os.path.isfile(mysqld_exe):
            return False

        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        if not os.path.isdir(os.path.join(data_dir, "mysql")) and os.path.isfile(install_db_exe):
            print("[Database] Đang khởi tạo thư mục dữ liệu cho MySQL Portable lần đầu...")
            os.makedirs(data_dir, exist_ok=True)
            subprocess.run(
                [install_db_exe, f"--datadir={data_dir}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags
            )

        print(f"[Database] Đang tự động khởi chạy MySQL Portable từ: {mysqld_exe} ...")
        try:
            self.mysql_proc = subprocess.Popen(
                [
                    mysqld_exe,
                    f"--datadir={data_dir}",
                    f"--port={port}",
                    f"--bind-address={host}"
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags
            )
            for _ in range(20):
                if self._is_port_open(host, port):
                    print(f"[Database] MySQL Portable đã khởi chạy thành công tại {host}:{port}!")
                    return True
                time.sleep(0.5)
        except Exception as e:
            print(f"[Database] Không thể khởi chạy MySQL Portable: {e}")

        return False

    def stop_portable_mysql(self):
        """Đóng kết nối bền vững và tắt tiến trình MySQL Portable khi đóng chương trình"""
        with self.lock:
            if self._mysql_conn is not None:
                try:
                    self._mysql_conn.close()
                except Exception:
                    pass
                self._mysql_conn = None

            if self._sqlite_conn is not None:
                try:
                    self._sqlite_conn.close()
                except Exception:
                    pass
                self._sqlite_conn = None

        if self.mysql_proc and self.mysql_proc.poll() is None:
            print("[Database] Đang dừng dịch vụ MySQL Portable...")
            try:
                mysqladmin_exe = os.path.join(self.portable_mysql_dir, "bin", "mysqladmin.exe")
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                if os.path.isfile(mysqladmin_exe):
                    subprocess.run(
                        [
                            mysqladmin_exe,
                            f"--host={self.config['host']}",
                            f"--port={self.config['port']}",
                            f"--user={self.config['user']}",
                            "shutdown"
                        ],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=5,
                        creationflags=creationflags
                    )
                else:
                    self.mysql_proc.terminate()
                self.mysql_proc.wait(timeout=5)
            except Exception:
                try:
                    self.mysql_proc.kill()
                except Exception:
                    pass
            self.mysql_proc = None

    def _get_mysql_connection(self):
        """Lấy kết nối MySQL (tự động reconnect nếu kết nối bị ngắt)"""
        if self._mysql_conn is None:
            self._mysql_conn = pymysql.connect(
                host=self.config["host"],
                user=self.config["user"],
                password=self.config["password"],
                database=self.config["database"],
                port=self.config["port"],
                autocommit=True,
                connect_timeout=3,
                cursorclass=pymysql.cursors.DictCursor
            )
        else:
            self._mysql_conn.ping(reconnect=True)
        return self._mysql_conn

    def _get_sqlite_connection(self):
        """Lấy kết nối SQLite dự phòng"""
        if self._sqlite_conn is None:
            os.makedirs(os.path.dirname(self.sqlite_path), exist_ok=True)
            self._sqlite_conn = sqlite3.connect(self.sqlite_path, check_same_thread=False)
            self._sqlite_conn.row_factory = sqlite3.Row
        return self._sqlite_conn

    def init_database(self):
        """Kiểm tra kết nối MySQL và tự động tạo Database/Bảng (hoặc khởi tạo SQLite dự phòng)"""
        if HAS_PYMYSQL:
            self.start_portable_mysql_if_needed()
            try:
                temp_conn = pymysql.connect(
                    host=self.config["host"],
                    user=self.config["user"],
                    password=self.config["password"],
                    port=self.config["port"],
                    autocommit=True,
                    connect_timeout=3
                )
                with temp_conn.cursor() as cursor:
                    cursor.execute(
                        f"CREATE DATABASE IF NOT EXISTS {self.config['database']} "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                    )
                temp_conn.close()

                with self.lock:
                    conn = self._get_mysql_connection()
                    with conn.cursor() as cursor:
                        cursor.execute("""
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
                        """)
                self.use_mysql = True
                print(f"[Database] Đã kết nối và khởi tạo MySQL ({self.config['database']}) thành công.")
                return
            except Exception as e:
                print(f"[Database] Không kết nối được MySQL ({e}).")
                print(f"[Database] -> Tự động chuyển sang chế độ SQLite dự phòng tại: {self.sqlite_path}")

        self.use_mysql = False
        with self.lock:
            conn = self._get_sqlite_connection()
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pc_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pc_name TEXT NOT NULL,
                    cpu_percent REAL NOT NULL,
                    ram_percent REAL NOT NULL,
                    disk_percent REAL NOT NULL,
                    logged_at TEXT NOT NULL
                );
            """)
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_pc_name ON pc_metrics(pc_name);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_logged_at ON pc_metrics(logged_at);")
            conn.commit()
        print("[Database] Khởi tạo CSDL SQLite sẵn sàng hoạt động.")

    def insert_metric(self, pc_name: str, cpu: float, ram: float, disk: float, logged_at: str = None):
        """Lưu 1 bản ghi chỉ số phần cứng vào CSDL theo thời gian thực"""
        ts = logged_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.lock:
            try:
                if self.use_mysql:
                    conn = self._get_mysql_connection()
                    with conn.cursor() as cursor:
                        sql = """
                        INSERT INTO pc_metrics (pc_name, cpu_percent, ram_percent, disk_percent, logged_at)
                        VALUES (%s, %s, %s, %s, %s);
                        """
                        cursor.execute(sql, (pc_name, float(cpu), float(ram), float(disk), ts))
                else:
                    conn = self._get_sqlite_connection()
                    cursor = conn.cursor()
                    cursor.execute(
                        """
                        INSERT INTO pc_metrics (pc_name, cpu_percent, ram_percent, disk_percent, logged_at)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (pc_name, float(cpu), float(ram), float(disk), ts)
                    )
                    conn.commit()
            except Exception as e:
                print(f"[Database] Lỗi chèn dữ liệu Realtime: {e}")

    def get_recent_metrics(self, limit: int = config.HISTORY_LIMIT, pc_name: str = None) -> pd.DataFrame:
        """
        Truy vấn các bản ghi gần nhất và trả về đối tượng Pandas DataFrame.
        - Nếu chọn 1 máy cụ thể: lấy `limit` bản ghi mới nhất của máy đó.
        - Nếu chọn 'Tất cả': lấy `limit * số_máy` bản ghi mới nhất để đủ dữ liệu cho mọi máy.
        """
        with self.lock:
            try:
                filter_pc = bool(pc_name and pc_name != "Tất cả")
                if self.use_mysql:
                    conn = self._get_mysql_connection()
                    with conn.cursor() as cursor:
                        if filter_pc:
                            sql = """
                            SELECT id, pc_name, cpu_percent, ram_percent, disk_percent, logged_at
                            FROM pc_metrics
                            WHERE pc_name = %s
                            ORDER BY id DESC
                            LIMIT %s;
                            """
                            cursor.execute(sql, (pc_name, int(limit)))
                        else:
                            cursor.execute("SELECT COUNT(DISTINCT pc_name) AS cnt FROM pc_metrics;")
                            cnt_row = cursor.fetchone()
                            pc_count = max(1, int(cnt_row["cnt"]) if cnt_row else 1)
                            sql = """
                            SELECT id, pc_name, cpu_percent, ram_percent, disk_percent, logged_at
                            FROM pc_metrics
                            ORDER BY id DESC
                            LIMIT %s;
                            """
                            cursor.execute(sql, (int(limit) * pc_count,))
                        rows = cursor.fetchall()
                else:
                    conn = self._get_sqlite_connection()
                    cursor = conn.cursor()
                    if filter_pc:
                        cursor.execute(
                            """
                            SELECT id, pc_name, cpu_percent, ram_percent, disk_percent, logged_at
                            FROM pc_metrics
                            WHERE pc_name = ?
                            ORDER BY id DESC
                            LIMIT ?;
                            """,
                            (pc_name, int(limit))
                        )
                    else:
                        cursor.execute("SELECT COUNT(DISTINCT pc_name) FROM pc_metrics;")
                        cnt_row = cursor.fetchone()
                        pc_count = max(1, int(cnt_row[0]) if cnt_row else 1)
                        cursor.execute(
                            """
                            SELECT id, pc_name, cpu_percent, ram_percent, disk_percent, logged_at
                            FROM pc_metrics
                            ORDER BY id DESC
                            LIMIT ?;
                            """,
                            (int(limit) * pc_count,)
                        )
                    rows = [dict(r) for r in cursor.fetchall()]

                if not rows:
                    return pd.DataFrame(columns=["id", "pc_name", "cpu_percent", "ram_percent", "disk_percent", "logged_at"])

                df = pd.DataFrame(rows)
                df = df.sort_values(by="id", ascending=True).reset_index(drop=True)
                return df
            except Exception as e:
                print(f"[Database] Lỗi truy vấn dữ liệu: {e}")
                return pd.DataFrame(columns=["id", "pc_name", "cpu_percent", "ram_percent", "disk_percent", "logged_at"])

    def get_active_pcs(self) -> list:
        """Lấy danh sách tên các máy tính đã gửi dữ liệu"""
        with self.lock:
            try:
                if self.use_mysql:
                    conn = self._get_mysql_connection()
                    with conn.cursor() as cursor:
                        cursor.execute("SELECT DISTINCT pc_name FROM pc_metrics ORDER BY pc_name ASC;")
                        rows = cursor.fetchall()
                    return [row["pc_name"] for row in rows]
                else:
                    conn = self._get_sqlite_connection()
                    cursor = conn.cursor()
                    cursor.execute("SELECT DISTINCT pc_name FROM pc_metrics ORDER BY pc_name ASC;")
                    rows = cursor.fetchall()
                    return [row["pc_name"] for row in rows]
            except Exception as e:
                print(f"[Database] Lỗi lấy danh sách máy: {e}")
                return []

    def clear_metrics(self):
        """Xóa toàn bộ lịch sử đo lường để làm mới phiên theo dõi"""
        with self.lock:
            try:
                if self.use_mysql:
                    conn = self._get_mysql_connection()
                    with conn.cursor() as cursor:
                        cursor.execute("TRUNCATE TABLE pc_metrics;")
                else:
                    conn = self._get_sqlite_connection()
                    cursor = conn.cursor()
                    cursor.execute("DELETE FROM pc_metrics;")
                    conn.commit()
                print("[Database] Đã xóa toàn bộ dữ liệu lịch sử.")
            except Exception as e:
                print(f"[Database] Lỗi khi xóa dữ liệu: {e}")
