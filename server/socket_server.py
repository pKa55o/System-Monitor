import socket
import threading
import time
import json
from datetime import datetime
import config
from server.database import DatabaseManager


class MultiThreadedServer:
    """
    TCP Socket Server đa luồng kết hợp UDP LAN Auto-Discovery.
    - Lắng nghe TCP trên 0.0.0.0:9999 để nhận dữ liệu đồng thời từ nhiều Client.
    - Mở UDP cổng 9998 để trả lời tín hiệu tự dò tìm Server trong mạng LAN.
    - Theo dõi phiên kết nối và trạng thái Online/Offline của từng máy trạm.
    """

    def __init__(
        self,
        host: str = config.SERVER_BIND_HOST,
        port: int = config.SERVER_PORT,
        discovery_port: int = config.DISCOVERY_PORT,
        db_manager: DatabaseManager = None
    ):
        self.host = host
        self.port = port
        self.discovery_port = discovery_port
        self.db_manager = db_manager or DatabaseManager()
        self.lan_ip = self.get_lan_ip()

        self.server_socket = None
        self.udp_socket = None
        self.running = False

        self.lock = threading.Lock()
        # Quản lý kết nối socket đang mở: {socket: {"addr": (ip, port), "pc_name": str, "last_seen": float}}
        self.client_sessions = {}
        # Trạng thái realtime theo tên máy: {pc_name: {"ip": str, "last_seen": float, "cpu": float, "ram": float, "disk": float}}
        self.pc_live_state = {}

        # Callback bắn tín hiệu ngay khi nhận được gói tin mới để cập nhật Realtime
        self.on_metric_received = None

    @staticmethod
    def get_lan_ip() -> str:
        """Tự động lấy địa chỉ IPv4 mạng LAN thực tế của máy chạy Server"""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except Exception:
            pass
        try:
            ip = socket.gethostbyname(socket.gethostname())
            if ip:
                return ip
        except Exception:
            pass
        return "127.0.0.1"

    def get_connected_count(self) -> int:
        """Trả về số lượng kết nối TCP Client đang mở"""
        with self.lock:
            return len(self.client_sessions)

    def get_online_pcs(self) -> list:
        """Trả về danh sách các máy đang truyền dữ liệu Realtime (Online)"""
        now = time.time()
        with self.lock:
            active_socket_names = {
                info["pc_name"]
                for info in self.client_sessions.values()
                if info.get("pc_name")
            }
            online = []
            for pc_name, state in self.pc_live_state.items():
                if pc_name in active_socket_names or (now - state["last_seen"] <= config.CLIENT_TIMEOUT_SECONDS):
                    online.append(pc_name)
            return sorted(online)

    def is_pc_online(self, pc_name: str) -> bool:
        """Kiểm tra 1 máy cụ thể có đang Online truyền dữ liệu không"""
        return pc_name in self.get_online_pcs()

    def start(self):
        """Khởi động TCP Server nhận dữ liệu và UDP Server hỗ trợ tự động tìm IP qua LAN"""
        self.running = True

        # 1. Khởi tạo TCP Socket Server
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(50)
        print(
            f"[Network Server] Đang lắng nghe TCP tại {self.host}:{self.port} "
            f"(Local: 127.0.0.1:{self.port} | LAN IP: {self.lan_ip}:{self.port})"
        )

        accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        accept_thread.start()

        # 2. Khởi tạo UDP Auto-Discovery Responder cho các Client Agent trong mạng LAN
        try:
            self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp_socket.bind((self.host, self.discovery_port))
            udp_thread = threading.Thread(target=self._udp_discovery_loop, daemon=True)
            udp_thread.start()
            print(f"[Network Server] Đã bật UDP Auto-Discovery tại cổng {self.discovery_port}")
        except Exception as e:
            print(f"[Network Server] Không bật được UDP Discovery ({e}), vẫn dùng TCP bình thường.")

    def _udp_discovery_loop(self):
        """Lắng nghe bản tin UDP Broadcast từ Client Agent để tự động chỉ đường tới Server"""
        while self.running and self.udp_socket:
            try:
                data, addr = self.udp_socket.recvfrom(1024)
                msg = data.decode("utf-8", errors="ignore").strip()
                if msg == "PC_MONITOR_DISCOVER":
                    reply = json.dumps({
                        "service": "PC_RESOURCE_MONITOR",
                        "tcp_port": self.port,
                        "server_ip": self.lan_ip
                    }).encode("utf-8")
                    self.udp_socket.sendto(reply, addr)
            except OSError:
                break
            except Exception:
                continue

    def _accept_loop(self):
        """Vòng lặp chấp nhận kết nối TCP mới từ các Client"""
        while self.running:
            try:
                client_sock, client_addr = self.server_socket.accept()
                # Bật TCP KeepAlive để phát hiện nhanh nếu máy con rút dây mạng
                client_sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
                print(f"[Network Server] + Kết nối mới từ {client_addr[0]}:{client_addr[1]}")

                with self.lock:
                    self.client_sessions[client_sock] = {
                        "addr": client_addr,
                        "pc_name": None,
                        "connected_at": time.time(),
                        "last_seen": time.time()
                    }

                handler_thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_sock, client_addr),
                    daemon=True
                )
                handler_thread.start()
            except OSError:
                break
            except Exception as e:
                if self.running:
                    print(f"[Network Server] Lỗi accept kết nối: {e}")
                break

    @staticmethod
    def _clamp_percent(value) -> float:
        """Chuẩn hóa giá trị phần trăm hợp lệ trong khoảng [0.0, 100.0]"""
        try:
            v = float(value)
        except (TypeError, ValueError):
            return 0.0
        return round(max(0.0, min(100.0, v)), 1)

    def _handle_client(self, client_sock: socket.socket, client_addr):
        """Luồng riêng xử lý nhận luồng gói tin JSON Realtime từ 1 Client"""
        buffer = ""
        client_pc_name = None
        try:
            while self.running:
                data = client_sock.recv(config.BUFFER_SIZE)
                if not data:
                    break

                buffer += data.decode("utf-8", errors="ignore")

                # Xử lý từng gói tin JSON phân tách bởi '\n' (chống dính gói TCP)
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue

                    try:
                        record = json.loads(line)
                        pc_name = str(record.get("pc_name", "")).strip() or f"PC-{client_addr[0]}"
                        cpu = self._clamp_percent(record.get("cpu", 0.0))
                        ram = self._clamp_percent(record.get("ram", 0.0))
                        disk = self._clamp_percent(record.get("disk", 0.0))
                        timestamp = str(record.get("timestamp") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

                        client_pc_name = pc_name
                        now = time.time()

                        # 1. Cập nhật bảng trạng thái Realtime trong bộ nhớ
                        with self.lock:
                            if client_sock in self.client_sessions:
                                self.client_sessions[client_sock]["pc_name"] = pc_name
                                self.client_sessions[client_sock]["last_seen"] = now
                            self.pc_live_state[pc_name] = {
                                "ip": client_addr[0],
                                "last_seen": now,
                                "cpu": cpu,
                                "ram": ram,
                                "disk": disk,
                                "timestamp": timestamp
                            }

                        # 2. Ghi trực tiếp vào CSDL MySQL
                        self.db_manager.insert_metric(pc_name, cpu, ram, disk, logged_at=timestamp)

                        # 3. Kích hoạt sự kiện cập nhật Realtime lên Dashboard GUI
                        if self.on_metric_received:
                            self.on_metric_received({
                                "pc_name": pc_name,
                                "cpu": cpu,
                                "ram": ram,
                                "disk": disk,
                                "timestamp": timestamp,
                                "ip": client_addr[0]
                            })

                    except (json.JSONDecodeError, ValueError) as err:
                        print(f"[Network Server] Gói tin JSON lỗi từ {client_addr}: {err}")
        except (ConnectionResetError, BrokenPipeError, OSError):
            pass
        except Exception as e:
            print(f"[Network Server] Lỗi giao tiếp với {client_addr}: {e}")
        finally:
            with self.lock:
                self.client_sessions.pop(client_sock, None)
            try:
                client_sock.close()
            except Exception:
                pass
            tag = f"{client_pc_name} ({client_addr[0]}:{client_addr[1]})" if client_pc_name else f"{client_addr}"
            print(f"[Network Server] - Đã ngắt kết nối: {tag}")

    def stop(self):
        """Dừng Server và giải phóng toàn bộ kết nối TCP/UDP"""
        self.running = False
        with self.lock:
            for sock in list(self.client_sessions.keys()):
                try:
                    sock.close()
                except Exception:
                    pass
            self.client_sessions.clear()

        if self.udp_socket:
            try:
                self.udp_socket.close()
            except Exception:
                pass
            self.udp_socket = None

        if self.server_socket:
            try:
                self.server_socket.close()
            except Exception:
                pass
            self.server_socket = None
        print("[Network Server] Đã dừng TCP/UDP Socket Server.")
