import sys
from server.database import DatabaseManager
from server.socket_server import MultiThreadedServer
from ui.dashboard import MonitorDashboard
import config


def main():
    lan_ip = MultiThreadedServer.get_lan_ip()
    print("=" * 68)
    print(" KHỞI ĐỘNG HỆ THỐNG MÁY CHỦ GIÁM SÁT HIỆU NĂNG PHÒNG MÁY (REALTIME)")
    print(f" - Lắng nghe TCP Socket : {config.SERVER_BIND_HOST}:{config.SERVER_PORT}")
    print(f" - Địa chỉ máy cục bộ   : 127.0.0.1:{config.SERVER_PORT}")
    print(f" - Địa chỉ mạng LAN     : {lan_ip}:{config.SERVER_PORT} (dùng cho các máy trạm)")
    print(f" - Cổng UDP Auto-Find   : {config.DISCOVERY_PORT}")
    print(f" - Cấu hình MySQL DB    : {config.DB_CONFIG['database']}@{config.DB_CONFIG['host']}:{config.DB_CONFIG['port']}")
    print("=" * 68)

    # 1. Khởi tạo CSDL (tự bật MySQL Portable trong thư mục mysql/ nếu có)
    db_manager = DatabaseManager()
    db_manager.init_database()

    # 2. Khởi động TCP Socket Server đa luồng và UDP Auto-Discovery
    server_socket = MultiThreadedServer(
        host=config.SERVER_BIND_HOST,
        port=config.SERVER_PORT,
        discovery_port=config.DISCOVERY_PORT,
        db_manager=db_manager
    )
    server_socket.start()

    # 3. Khởi chạy Giao diện đồ họa Desktop (Tkinter + Matplotlib)
    app = MonitorDashboard(db_manager=db_manager, server_socket=server_socket)

    def on_closing():
        print("\n[Main] Đang đóng ứng dụng, ngắt kết nối Socket và dừng dịch vụ...")
        server_socket.stop()
        db_manager.stop_portable_mysql()
        app.destroy()
        sys.exit(0)

    app.protocol("WM_DELETE_WINDOW", on_closing)

    print("[Main] Đang mở giao diện giám sát Dashboard Realtime...")
    app.mainloop()


if __name__ == "__main__":
    main()
