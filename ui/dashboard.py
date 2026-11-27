import socket
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import config
from server.database import DatabaseManager
from server.socket_server import MultiThreadedServer
from server.data_analysis import PerformanceAnalyzer
from ui.charts import ChartRenderer


class MonitorDashboard(tk.Tk):
    """Giao diện Dashboard chính (Tkinter + Matplotlib)."""

    COLOR_BG = "#121316"
    COLOR_CARD = "#1A1B22"
    COLOR_BORDER = "#262833"
    COLOR_TEXT = "#F8FAFC"
    COLOR_SUBTEXT = "#64748B"
    COLOR_MUTED = "#94A3B8"
    COLOR_ALERT = "#EF4444"
    COLOR_ONLINE = "#10B981"

    def __init__(self, db_manager: DatabaseManager, server_socket: MultiThreadedServer = None):
        super().__init__()
        self.db = db_manager
        self.server_socket = server_socket
        self.chart_renderer = ChartRenderer()
        self.selected_pc = "Tất cả"
        self.view_mode = "timeline"

        self._realtime_dirty = False
        self._last_draw_time = 0.0

        if self.server_socket:
            self.server_socket.on_metric_received = self.notify_metric_received

        self.title("PC Resource Monitor — Giám sát Hiệu năng Thời gian thực")
        self.geometry("1180x750")
        self.minsize(1000, 640)
        self.configure(bg=self.COLOR_BG)

        self._setup_styles()
        self._build_layout()
        self._update_view_buttons()
        self._schedule_refresh()

    def notify_metric_received(self, record: dict):
        """Nhận tín hiệu Realtime từ Socket Server khi có dữ liệu mới"""
        self._realtime_dirty = True

    def _setup_styles(self):
        """Định dạng giao diện Dark Theme đồng nhất"""
        style = ttk.Style(self)
        style.theme_use("clam")

        # Combobox dark style đồng bộ tông màu khung
        style.configure(
            "Dark.TCombobox",
            fieldbackground=self.COLOR_CARD,
            background=self.COLOR_BORDER,
            foreground=self.COLOR_TEXT,
            darkcolor=self.COLOR_BORDER,
            lightcolor=self.COLOR_BORDER,
            arrowcolor=self.COLOR_MUTED,
            bordercolor=self.COLOR_BORDER,
            padding=5
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", self.COLOR_CARD)],
            selectbackground=[("readonly", self.COLOR_CARD)],
            selectforeground=[("readonly", self.COLOR_TEXT)]
        )

        self.option_add("*TCombobox*Listbox.background", self.COLOR_CARD)
        self.option_add("*TCombobox*Listbox.foreground", self.COLOR_TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", "#2A2E3D")
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")
        self.option_add("*TCombobox*Listbox.font", ("Segoe UI", 9))

    def _build_layout(self):
        # =========================================================
        # 1. HEADER BAR (TIÊU ĐỀ & TRẠNG THÁI HỆ THỐNG)
        # =========================================================
        header_frame = tk.Frame(self, bg=self.COLOR_BG, padx=18, pady=12)
        header_frame.pack(fill=tk.X)

        title_box = tk.Frame(header_frame, bg=self.COLOR_BG)
        title_box.pack(side=tk.LEFT)

        app_icon = tk.Label(
            title_box, text="🖥️", font=("Segoe UI", 13),
            fg=self.COLOR_MUTED, bg=self.COLOR_BG
        )
        app_icon.pack(side=tk.LEFT, padx=(0, 8))

        text_box = tk.Frame(title_box, bg=self.COLOR_BG)
        text_box.pack(side=tk.LEFT)

        title_lbl = tk.Label(
            text_box, text="PC RESOURCE MONITOR",
            font=("Segoe UI", 12, "bold"), fg=self.COLOR_TEXT, bg=self.COLOR_BG
        )
        title_lbl.pack(anchor=tk.W)

        sub_title_lbl = tk.Label(
            text_box, text="Hệ thống Giám sát Hiệu năng Thời gian thực (Client - Server)",
            font=("Segoe UI", 8), fg=self.COLOR_SUBTEXT, bg=self.COLOR_BG
        )
        sub_title_lbl.pack(anchor=tk.W)

        # Hộp trạng thái góc phải
        status_box = tk.Frame(
            header_frame, bg=self.COLOR_CARD,
            highlightbackground=self.COLOR_BORDER, highlightthickness=1,
            padx=12, pady=5
        )
        status_box.pack(side=tk.RIGHT)

        self.status_dot = tk.Label(
            status_box, text="●", font=("Segoe UI", 9, "bold"),
            fg=self.COLOR_ONLINE, bg=self.COLOR_CARD
        )
        self.status_dot.pack(side=tk.LEFT, padx=(0, 6))

        lan_ip = self.server_socket.lan_ip if self.server_socket else "127.0.0.1"
        self.status_label = tk.Label(
            status_box,
            text=f"LAN IP: {lan_ip}:{config.SERVER_PORT}  |  Online: 0 máy  |  CSDL: {self.db.backend_name}",
            font=("Segoe UI", 9), fg=self.COLOR_MUTED, bg=self.COLOR_CARD
        )
        self.status_label.pack(side=tk.LEFT)

        # =========================================================
        # 2. CONTROL BAR (THANH ĐIỀU KHIỂN & BỘ LỌC)
        # =========================================================
        control_frame = tk.Frame(self, bg=self.COLOR_BG, padx=18, pady=4)
        control_frame.pack(fill=tk.X)

        # Bộ lọc máy trạm
        filter_box = tk.Frame(control_frame, bg=self.COLOR_BG)
        filter_box.pack(side=tk.LEFT)

        lbl_filter_icon = tk.Label(
            filter_box, text="💻", font=("Segoe UI", 10),
            fg=self.COLOR_MUTED, bg=self.COLOR_BG
        )
        lbl_filter_icon.pack(side=tk.LEFT, padx=(0, 4))

        lbl_filter = tk.Label(
            filter_box, text="Chọn máy trạm:", font=("Segoe UI", 9, "bold"),
            fg=self.COLOR_MUTED, bg=self.COLOR_BG
        )
        lbl_filter.pack(side=tk.LEFT, padx=(0, 6))

        self.pc_combobox = ttk.Combobox(
            filter_box, values=["Tất cả"], state="readonly", width=20,
            style="Dark.TCombobox", font=("Segoe UI", 9)
        )
        self.pc_combobox.set("Tất cả")
        self.pc_combobox.pack(side=tk.LEFT, padx=(0, 16))
        self.pc_combobox.bind("<<ComboboxSelected>>", self._on_pc_changed)

        # Các nút chuyển chế độ đồ thị
        self.btn_timeline = tk.Button(
            control_frame, text=" 📈  Thời gian thực ",
            font=("Segoe UI", 9), relief="flat", bd=0, padx=12, pady=5,
            cursor="hand2", command=self._set_timeline_view
        )
        self.btn_timeline.pack(side=tk.LEFT, padx=3)

        self.btn_compare = tk.Button(
            control_frame, text=" 📊  So sánh các máy ",
            font=("Segoe UI", 9), relief="flat", bd=0, padx=12, pady=5,
            cursor="hand2", command=self._set_comparison_view
        )
        self.btn_compare.pack(side=tk.LEFT, padx=3)

        # Nút chức năng phụ bên phải
        self.btn_clear = tk.Button(
            control_frame, text=" 🗑️  Xóa CSDL ",
            font=("Segoe UI", 9), relief="flat", bd=0, padx=10, pady=5,
            bg="#1A1C24", fg=self.COLOR_MUTED, activebackground="#262A36", activeforeground=self.COLOR_TEXT,
            cursor="hand2", command=self._clear_data
        )
        self.btn_clear.pack(side=tk.RIGHT, padx=3)

        self.btn_refresh = tk.Button(
            control_frame, text=" 🔄  Làm mới ",
            font=("Segoe UI", 9), relief="flat", bd=0, padx=10, pady=5,
            bg="#1A1C24", fg=self.COLOR_MUTED, activebackground="#262A36", activeforeground=self.COLOR_TEXT,
            cursor="hand2", command=self.update_dashboard
        )
        self.btn_refresh.pack(side=tk.RIGHT, padx=3)

        # =========================================================
        # 3. Các thẻ thống kê tổng hợp (Summary Cards)
        # =========================================================
        cards_frame = tk.Frame(self, bg=self.COLOR_BG, padx=18, pady=8)
        cards_frame.pack(fill=tk.X)

        # Thẻ CPU
        self.card_cpu = self._create_card(
            cards_frame,
            icon="⚡",
            title_text="CPU TRUNG BÌNH",
            default_val="0.0%",
            sub_text="Hiện tại: 0.0%  |  Max: 0.0%  |  Std: ±0.0%"
        )
        self.card_cpu.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        # Thẻ RAM
        self.card_ram = self._create_card(
            cards_frame,
            icon="🧠",
            title_text="RAM TRUNG BÌNH",
            default_val="0.0%",
            sub_text="Hiện tại: 0.0%  |  Số mẫu: 0"
        )
        self.card_ram.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)

        # Thẻ Disk
        self.card_disk = self._create_card(
            cards_frame,
            icon="💾",
            title_text="Ổ ĐĨA (DISK)",
            default_val="0.0%",
            sub_text="Trạng thái: 🟢 ONLINE"
        )
        self.card_disk.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6)

        # Thẻ Quá tải
        self.card_overload = self._create_card(
            cards_frame,
            icon="🛡️",
            title_text=f"CẢNH BÁO QUÁ TẢI (>{int(config.OVERLOAD_THRESHOLD)}%)",
            default_val="0 lần",
            sub_text="Hệ thống hoạt động ổn định"
        )
        self.card_overload.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(6, 0))

        # =========================================================
        # 4. KHU VỰC NHÚNG ĐỒ THỊ MATPLOTLIB
        # =========================================================
        chart_container = tk.Frame(
            self, bg="#18191E",
            highlightbackground=self.COLOR_BORDER, highlightthickness=1
        )
        chart_container.pack(fill=tk.BOTH, expand=True, padx=18, pady=(4, 16))

        self.canvas = FigureCanvasTkAgg(self.chart_renderer.figure, master=chart_container)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

    def _create_card(self, parent, icon: str, title_text: str, default_val: str, sub_text: str):
        """Tạo một thẻ thống kê trên Dashboard."""
        card = tk.Frame(
            parent, bg=self.COLOR_CARD,
            highlightbackground=self.COLOR_BORDER, highlightthickness=1,
            padx=14, pady=10
        )

        # Hàng 1: Icon + tiêu đề
        top_row = tk.Frame(card, bg=self.COLOR_CARD)
        top_row.pack(fill=tk.X)

        icon_lbl = tk.Label(
            top_row, text=icon, font=("Segoe UI", 10),
            fg=self.COLOR_MUTED, bg=self.COLOR_CARD
        )
        icon_lbl.pack(side=tk.LEFT, padx=(0, 6))

        title_lbl = tk.Label(
            top_row, text=title_text, font=("Segoe UI", 8, "bold"),
            fg=self.COLOR_MUTED, bg=self.COLOR_CARD
        )
        title_lbl.pack(side=tk.LEFT)

        # Hàng 2: Giá trị chính
        val_lbl = tk.Label(
            card, text=default_val, font=("Segoe UI", 21, "bold"),
            fg=self.COLOR_TEXT, bg=self.COLOR_CARD
        )
        val_lbl.pack(anchor=tk.W, pady=(3, 1))

        # Hàng 3: Thông tin phụ
        sub_lbl = tk.Label(
            card, text=sub_text, font=("Segoe UI", 8),
            fg=self.COLOR_SUBTEXT, bg=self.COLOR_CARD
        )
        sub_lbl.pack(anchor=tk.W)

        card.icon_label = icon_lbl
        card.value_label = val_lbl
        card.sub_label = sub_lbl
        return card

    def _update_view_buttons(self):
        """Cập nhật trạng thái nút chuyển chế độ đồ thị."""
        if self.view_mode == "timeline":
            self.btn_timeline.config(
                bg="#2A2E3D", fg=self.COLOR_TEXT, font=("Segoe UI", 9, "bold"),
                activebackground="#33384A", activeforeground="#FFFFFF"
            )
            self.btn_compare.config(
                bg="#1A1C24", fg=self.COLOR_MUTED, font=("Segoe UI", 9),
                activebackground="#242733", activeforeground=self.COLOR_TEXT
            )
        else:
            self.btn_timeline.config(
                bg="#1A1C24", fg=self.COLOR_MUTED, font=("Segoe UI", 9),
                activebackground="#242733", activeforeground=self.COLOR_TEXT
            )
            self.btn_compare.config(
                bg="#2A2E3D", fg=self.COLOR_TEXT, font=("Segoe UI", 9, "bold"),
                activebackground="#33384A", activeforeground="#FFFFFF"
            )

    def _on_pc_changed(self, event=None):
        self.selected_pc = self.pc_combobox.get()
        self.update_dashboard()

    def _set_timeline_view(self):
        self.view_mode = "timeline"
        self._update_view_buttons()
        self.update_dashboard()

    def _set_comparison_view(self):
        self.view_mode = "comparison"
        self._update_view_buttons()
        self.update_dashboard()

    def _clear_data(self):
        if messagebox.askyesno("Xác nhận", "Bạn có muốn xóa toàn bộ lịch sử đo lường trong CSDL không?"):
            self.db.clear_metrics()
            self.selected_pc = "Tất cả"
            self.pc_combobox.set("Tất cả")
            self.update_dashboard()

    def _schedule_refresh(self):
        """Kiểm tra và làm mới giao diện định kỳ (giới hạn vẽ lại tối đa 2 lần/giây)."""
        now = time.time()
        elapsed = now - self._last_draw_time
        if (self._realtime_dirty and elapsed >= 0.5) or (elapsed >= config.GUI_REFRESH_INTERVAL / 1000.0):
            self._realtime_dirty = False
            self._last_draw_time = now
            self.update_dashboard()
        self.after(250, self._schedule_refresh)

    def update_dashboard(self):
        """Truy vấn dữ liệu từ CSDL, phân tích bằng NumPy/Pandas và cập nhật đồ thị Realtime"""
        try:
            # 1. Cập nhật thông tin trạng thái kết nối & LAN IP
            if self.server_socket:
                online_pcs = self.server_socket.get_online_pcs()
                conn_count = self.server_socket.get_connected_count()
                lan_ip = self.server_socket.lan_ip
            else:
                online_pcs = []
                conn_count = 0
                lan_ip = "127.0.0.1"

            self.status_label.config(
                text=f"LAN IP: {lan_ip}:{config.SERVER_PORT}  |  "
                     f"Online: {len(online_pcs)} máy ({conn_count} socket)  |  CSDL: {self.db.backend_name}"
            )
            self.status_dot.config(fg=self.COLOR_ONLINE if online_pcs else self.COLOR_SUBTEXT)

            # 2. Cập nhật danh sách máy tính trong Combobox
            active_pcs = self.db.get_active_pcs()
            current_values = ["Tất cả"] + active_pcs
            if list(self.pc_combobox["values"]) != current_values:
                self.pc_combobox["values"] = current_values
                if self.selected_pc not in current_values:
                    self.selected_pc = "Tất cả"
                    self.pc_combobox.set("Tất cả")

            # 3. Truy vấn dữ liệu theo bộ lọc máy
            df_filtered = self.db.get_recent_metrics(
                limit=config.HISTORY_LIMIT,
                pc_name=self.selected_pc
            )

            # 4. Tính toán thống kê bằng NumPy & Pandas
            stats = PerformanceAnalyzer.calculate_summary(df_filtered)
            self.card_cpu.value_label.config(text=f"{stats['avg_cpu']}%")
            self.card_cpu.sub_label.config(
                text=f"Hiện tại: {stats['latest_cpu']}%  |  Max: {stats['max_cpu']}%  |  Std: ±{stats['std_cpu']}%"
            )

            self.card_ram.value_label.config(text=f"{stats['avg_ram']}%")
            self.card_ram.sub_label.config(
                text=f"Hiện tại: {stats['latest_ram']}%  |  Số mẫu: {stats['total_samples']}"
            )

            if self.selected_pc == "Tất cả":
                status_str = f"Đang Online: {len(online_pcs)}/{len(active_pcs)} máy"
            else:
                is_on = self.selected_pc in online_pcs
                status_str = f"{self.selected_pc}: {'🟢 ONLINE' if is_on else '⚪ OFFLINE'}"

            self.card_disk.value_label.config(text=f"{stats['avg_disk']}%")
            self.card_disk.sub_label.config(text=status_str)

            # Xử lý thẻ cảnh báo quá tải: Chỉ hiển thị màu đỏ khi thực sự có quá tải
            overloaded_cnt = stats["overloaded_count"]
            self.card_overload.value_label.config(text=f"{overloaded_cnt} lần")
            if overloaded_cnt > 0:
                self.card_overload.icon_label.config(text="⚠️", fg=self.COLOR_ALERT)
                self.card_overload.value_label.config(fg=self.COLOR_ALERT)
                self.card_overload.sub_label.config(
                    text="Cảnh báo: Phát hiện CPU > 80%!", fg=self.COLOR_ALERT
                )
            else:
                self.card_overload.icon_label.config(text="🛡️", fg=self.COLOR_MUTED)
                self.card_overload.value_label.config(fg=self.COLOR_TEXT)
                self.card_overload.sub_label.config(
                    text="Hệ thống hoạt động ổn định", fg=self.COLOR_SUBTEXT
                )

            # 5. Vẽ đồ thị Matplotlib tương ứng với chế độ xem
            if self.view_mode == "timeline":
                self.chart_renderer.plot_timeline(df_filtered, selected_pc=self.selected_pc)
            else:
                df_all = (
                    df_filtered
                    if self.selected_pc == "Tất cả"
                    else self.db.get_recent_metrics(limit=config.HISTORY_LIMIT, pc_name="Tất cả")
                )
                grouped_df = PerformanceAnalyzer.group_by_pc(df_all)
                self.chart_renderer.plot_comparison(grouped_df)

            self.canvas.draw_idle()
        except Exception as e:
            print(f"[GUI Error] Lỗi cập nhật Dashboard: {e}")
