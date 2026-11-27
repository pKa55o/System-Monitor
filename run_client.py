import argparse
import socket
import sys
import config
from client.monitor_client import ResourceMonitorClient


def main():
    default_name = socket.gethostname()
    parser = argparse.ArgumentParser(description="Chạy Client gửi thông số phần cứng về Server")
    parser.add_argument("--name", type=str, default=default_name, help=f"Tên định danh máy (mặc định: {default_name})")
    parser.add_argument("--host", type=str, default="auto", help="IP của Server (mặc định: 'auto' tự tìm trong LAN)")
    parser.add_argument("--port", type=int, default=config.SERVER_PORT, help=f"Cổng TCP Server (mặc định: {config.SERVER_PORT})")
    parser.add_argument("--interval", type=float, default=config.CLIENT_SEND_INTERVAL, help=f"Chu kỳ gửi (mặc định: {config.CLIENT_SEND_INTERVAL}s)")
    args = parser.parse_args()

    client = ResourceMonitorClient(
        pc_name=args.name,
        host=args.host,
        port=args.port,
        discovery_port=config.DISCOVERY_PORT,
    )

    print("=" * 56)
    print(" CLIENT GIÁM SÁT HIỆU NĂNG MÁY TÍNH")
    print(f" - Tên máy : {args.name}")
    print(f" - Server  : {args.host}:{args.port}")
    print(f" - Chu kỳ  : {args.interval}s")
    print("=" * 56)

    try:
        client.start(interval=args.interval)
    except KeyboardInterrupt:
        print("\n[Client] Nhận tín hiệu dừng...")
        client.stop()
        sys.exit(0)


if __name__ == "__main__":
    main()
