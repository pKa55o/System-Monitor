# PC Resource Monitor — Hệ thống Giám sát Hiệu năng Máy tính Từ xa

Đồ án môn học **Lập trình Python**. Hệ thống giám sát tài nguyên phần cứng (`% CPU`, `% RAM`, `% Disk`) của một hoặc nhiều máy tính theo thời gian thực theo mô hình **Client - Server**.

## 1. Kiến trúc & Công nghệ sử dụng

- **Client (`client/monitor_client.py`, `run_client.py`):** Thu thập thông số phần cứng thực tế mỗi `1.0` giây bằng `psutil` (có cơ chế dự phòng qua Windows API `ctypes` nếu máy đích chưa cài `psutil`), tự dò tìm Server qua UDP Broadcast cổng `9998` và gửi gói JSON qua TCP Socket.
- **Socket Server (`server/socket_server.py`):** TCP Socket Server đa luồng lắng nghe tại `0.0.0.0:9999`, xử lý đồng thời nhiều Client, theo dõi trạng thái Online/Offline và mở UDP Auto-Discovery ở cổng `9998`.
- **Database (`server/database.py`, `database/schema.sql`):** Tự động khởi chạy MySQL Portable trong thư mục `mysql/` (không cần cài XAMPP ngoài), lưu dữ liệu vào database `pc_monitor` (bảng `pc_metrics`) và tự chuyển sang SQLite nếu MySQL không khả dụng.
- **Data Analysis (`server/data_analysis.py`):** Tính `mean`, `std`, `max` bằng **NumPy**; lọc cảnh báo quá tải `CPU > 80%`, tính đường trung bình trượt `MA-5` và `groupby` theo máy bằng **Pandas**.
- **Desktop UI (`ui/dashboard.py`, `ui/charts.py`):** Giao diện Tkinter nền tối tích hợp biểu đồ Matplotlib thời gian thực (biểu đồ đường theo thời gian và biểu đồ cột so sánh các máy).

## 2. Cấu trúc thư mục

```text
final/
├── config.py                # Cấu hình IP/Port, DB, chu kỳ làm mới, ngưỡng cảnh báo
├── run_server.py            # Entry point phía Server (DB + Socket Server + UI)
├── run_client.py            # Entry point phía Client
├── requirements.txt         # Danh sách thư viện Python cần thiết
├── README.md
├── client/
│   ├── __init__.py
│   └── monitor_client.py    # Thu thập thông số phần cứng & kết nối TCP/UDP (chạy độc lập được)
├── server/
│   ├── __init__.py
│   ├── database.py          # Quản lý MySQL Portable / SQLite
│   ├── socket_server.py     # TCP Socket Server đa luồng & UDP Discovery
│   └── data_analysis.py     # Thống kê NumPy & Pandas
├── ui/
│   ├── __init__.py
│   ├── dashboard.py         # Giao diện Dashboard Tkinter
│   └── charts.py            # Vẽ biểu đồ Matplotlib
├── database/
│   └── schema.sql           # Script SQL tạo CSDL và bảng pc_metrics
└── mysql/                   # Bộ MySQL/MariaDB Portable tích hợp sẵn
```

## 3. Hướng dẫn chạy

### Cài thư viện (nếu chưa có)
```powershell
pip install -r requirements.txt
```

### Bước 1: Chạy Server & Dashboard
```powershell
python run_server.py
```
Góc trên bên phải của giao diện sẽ hiển thị địa chỉ LAN IP của máy chủ (ví dụ `LAN IP: 192.168.1.10:9999`).

### Bước 2: Chạy Client trên máy cần giám sát
- Chạy ngay trên máy hiện tại (hoặc trong mạng LAN, tự tìm Server):
  ```powershell
  python run_client.py
  ```
- Hoặc chỉ định rõ IP Server và tên máy:
  ```powershell
  python run_client.py --host 192.168.1.10 --name "May-Ban-A"
  ```
- Nếu muốn mang sang máy khác trong LAN mà không cần copy cả project, chỉ cần copy duy nhất file `client/monitor_client.py` và chạy:
  ```powershell
  python monitor_client.py
  ```
