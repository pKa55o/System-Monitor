import argparse
import ctypes
import json
import os
import shutil
import socket
import time

try:
    import config
    DEFAULT_HOST = config.SERVER_HOST
    DEFAULT_PORT = config.SERVER_PORT
    DEFAULT_DISCOVERY_PORT = config.DISCOVERY_PORT
    DEFAULT_INTERVAL = config.CLIENT_SEND_INTERVAL
except ImportError:
    DEFAULT_HOST = "127.0.0.1"
    DEFAULT_PORT = 9999
    DEFAULT_DISCOVERY_PORT = 9998
    DEFAULT_INTERVAL = 1.0

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False


class _WindowsNativeMetrics:
    """Đọc % CPU, RAM, Disk bằng Windows API (ctypes) + shutil khi chưa cài psutil."""

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    class _MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_uint32),
            ("dwMemoryLoad", ctypes.c_uint32),
            ("ullTotalPhys", ctypes.c_uint64),
            ("ullAvailPhys", ctypes.c_uint64),
            ("ullTotalPageFile", ctypes.c_uint64),
            ("ullAvailPageFile", ctypes.c_uint64),
            ("ullTotalVirtual", ctypes.c_uint64),
            ("ullAvailVirtual", ctypes.c_uint64),
            ("ullAvailExtendedVirtual", ctypes.c_uint64),
        ]

    def __init__(self):
        self._prev_idle = 0
        self._prev_kernel = 0
        self._prev_user = 0
        self.cpu_percent()

    @staticmethod
    def _ft_to_int(ft) -> int:
        return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)

    def cpu_percent(self) -> float:
        if os.name != "nt":
            return 10.0
        idle, kernel, user = self._FILETIME(), self._FILETIME(), self._FILETIME()
        ok = ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        )
        if not ok:
            return 0.0

        i_val = self._ft_to_int(idle)
        k_val = self._ft_to_int(kernel)
        u_val = self._ft_to_int(user)

        d_idle = i_val - self._prev_idle
        d_total = (k_val - self._prev_kernel) + (u_val - self._prev_user)

        self._prev_idle, self._prev_kernel, self._prev_user = i_val, k_val, u_val
        if d_total <= 0:
            return 0.0
        busy = max(0, d_total - d_idle)
        return round(min(100.0, (busy / d_total) * 100.0), 1)

    def ram_percent(self) -> float:
        if os.name != "nt":
            return 50.0
        stat = self._MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(self._MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return round(float(stat.dwMemoryLoad), 1)
        return 0.0

    @staticmethod
    def disk_percent() -> float:
        usage = shutil.disk_usage(os.path.abspath(os.sep))
        if usage.total <= 0:
            return 0.0
        return round((usage.used / usage.total) * 100.0, 1)


class ResourceMonitorClient:
    """Client thu thập % CPU, RAM, Disk và gửi về Server qua TCP Socket."""

    def __init__(
        self,
        pc_name: str,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        discovery_port: int = DEFAULT_DISCOVERY_PORT
    ):
        self.pc_name = pc_name
        self.host = host
        self.port = port
        self.discovery_port = discovery_port
        self.running = False
        self.sock = None

        if HAS_PSUTIL:
            psutil.cpu_percent(interval=None)
            self._native = None
        else:
            self._native = _WindowsNativeMetrics()

    @staticmethod
    def discover_server(discovery_port: int = DEFAULT_DISCOVERY_PORT, timeout: float = 1.5) -> tuple:
        """Tìm IP và cổng TCP của Server trong mạng LAN bằng UDP Broadcast."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp_sock:
                udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                udp_sock.settimeout(timeout)
                msg = b"PC_MONITOR_DISCOVER"
                for target_ip in ("127.0.0.1", "255.255.255.255"):
                    try:
                        udp_sock.sendto(msg, (target_ip, discovery_port))
                    except Exception:
                        pass
                data, addr = udp_sock.recvfrom(1024)
                info = json.loads(data.decode("utf-8", errors="ignore"))
                if info.get("service") == "PC_RESOURCE_MONITOR":
                    return addr[0], int(info.get("tcp_port", DEFAULT_PORT))
        except Exception:
            pass
        return None, None

    def collect_metrics(self) -> dict:
        """Thu thập thông số CPU, RAM, Disk hiện tại của máy."""
        if HAS_PSUTIL:
            cpu = float(psutil.cpu_percent(interval=None))
            if cpu == 0.0:
                cpu = float(psutil.cpu_percent(interval=0.15))
            ram = float(psutil.virtual_memory().percent)
            disk = float(psutil.disk_usage(os.path.abspath(os.sep)).percent)
        else:
            cpu = self._native.cpu_percent()
            ram = self._native.ram_percent()
            disk = self._native.disk_percent()

        return {
            "pc_name": self.pc_name,
            "cpu": round(cpu, 1),
            "ram": round(ram, 1),
            "disk": round(disk, 1),
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        }

    def connect(self) -> bool:
        """Kết nối tới Server qua TCP (tự dò tìm LAN nếu host='auto')."""
        target_host = self.host
        target_port = self.port

        if target_host.lower() == "auto":
            found_ip, found_port = self.discover_server(self.discovery_port)
            if found_ip:
                target_host, target_port = found_ip, found_port
                print(f"[{self.pc_name}] Tìm thấy Server tại {target_host}:{target_port}")
            else:
                target_host = "127.0.0.1"

        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            self.sock.settimeout(4.0)
            self.sock.connect((target_host, target_port))
            print(f"[{self.pc_name}] Đã kết nối Server {target_host}:{target_port}")
            return True
        except Exception as e:
            print(f"[{self.pc_name}] Đang chờ Server {target_host}:{target_port} ({e})...")
            self._close_socket()
            return False

    def _close_socket(self):
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def start(self, interval: float = DEFAULT_INTERVAL):
        """Vòng lặp đọc phần cứng và gửi dữ liệu định kỳ về Server."""
        interval = max(0.2, float(interval))
        self.running = True
        engine = "psutil" if HAS_PSUTIL else "Windows API (ctypes)"
        print(f"[{self.pc_name}] Bắt đầu gửi dữ liệu (chu kỳ {interval}s | engine: {engine})...")

        while self.running:
            if not self.sock and not self.connect():
                time.sleep(2.0)
                continue

            t_start = time.monotonic()
            try:
                data = self.collect_metrics()
                payload = json.dumps(data) + "\n"
                self.sock.sendall(payload.encode("utf-8"))
                print(
                    f"[{self.pc_name}] [{data['timestamp'].split(' ')[-1]}] "
                    f"CPU: {data['cpu']:5.1f}% | RAM: {data['ram']:5.1f}% | Disk: {data['disk']:5.1f}%"
                )
            except (socket.error, BrokenPipeError, ConnectionResetError, OSError) as e:
                print(f"[{self.pc_name}] Mất kết nối ({e}). Đang thử lại...")
                self._close_socket()
                time.sleep(1.5)
                continue

            elapsed = time.monotonic() - t_start
            time.sleep(max(0.05, interval - elapsed))

    def stop(self):
        """Dừng Client và đóng kết nối."""
        self.running = False
        self._close_socket()
        print(f"[{self.pc_name}] Đã dừng Client.")


if __name__ == "__main__":
    default_name = socket.gethostname()
    parser = argparse.ArgumentParser(description="Client Agent thu thập hiệu năng máy tính")
    parser.add_argument("--name", type=str, default=default_name, help="Tên máy hiển thị trên Dashboard")
    parser.add_argument("--host", type=str, default="auto", help="IP Server ('auto' để tự tìm trong LAN)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Cổng TCP của Server")
    parser.add_argument("--interval", type=float, default=DEFAULT_INTERVAL, help="Chu kỳ gửi (giây)")
    args = parser.parse_args()

    cli = ResourceMonitorClient(
        pc_name=args.name,
        host=args.host,
        port=args.port,
        discovery_port=DEFAULT_DISCOVERY_PORT,
    )
    try:
        cli.start(interval=args.interval)
    except KeyboardInterrupt:
        print("\n[Client] Đang dừng...")
        cli.stop()
