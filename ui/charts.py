import matplotlib
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
import pandas as pd
import config
from server.data_analysis import PerformanceAnalyzer


class ChartRenderer:
    """Vẽ biểu đồ hiệu năng bằng Matplotlib trên nền Dark UI."""

    COLOR_CPU = "#10B981"
    COLOR_CPU_SMOOTH = "#6EE7B7"
    COLOR_RAM = "#0EA5E9"
    COLOR_DISK = "#F59E0B"
    COLOR_ALERT = "#EF4444"

    BG_FIGURE = "#18191E"
    BG_AXES = "#131418"
    COLOR_GRID = "#22242C"
    COLOR_SPINE = "#2A2D38"
    COLOR_TEXT = "#E2E8F0"
    COLOR_SUBTEXT = "#94A3B8"

    def __init__(self):
        self.figure = Figure(figsize=(9, 4.8), dpi=100)
        self.figure.patch.set_facecolor(self.BG_FIGURE)

    def _style_axes(self, ax):
        ax.set_facecolor(self.BG_AXES)
        ax.tick_params(colors=self.COLOR_SUBTEXT, labelsize=9, width=0.8, length=3.5)
        ax.xaxis.label.set_color(self.COLOR_SUBTEXT)
        ax.xaxis.label.set_fontsize(9)
        ax.yaxis.label.set_color(self.COLOR_SUBTEXT)
        ax.yaxis.label.set_fontsize(9)
        ax.title.set_color(self.COLOR_TEXT)
        for spine in ax.spines.values():
            spine.set_color(self.COLOR_SPINE)
            spine.set_linewidth(1.0)
        ax.grid(True, color=self.COLOR_GRID, linestyle="--", linewidth=0.7, alpha=0.8)

    def plot_timeline(self, df: pd.DataFrame, selected_pc: str = "Tất cả"):
        """Vẽ biểu đồ đường biểu diễn CPU, RAM, Disk theo thời gian thực"""
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        self._style_axes(ax)

        data_to_plot = PerformanceAnalyzer.prepare_timeline_series(
            df, selected_pc=selected_pc, limit=config.HISTORY_LIMIT
        )

        if data_to_plot is None or data_to_plot.empty:
            ax.text(
                0.5, 0.5,
                "Đang chờ dữ liệu Realtime từ các máy trạm (Client)...\n\n"
                "Khởi chạy Client trên máy trạm để bắt đầu giám sát:\n"
                "python run_client.py",
                horizontalalignment="center",
                verticalalignment="center",
                transform=ax.transAxes,
                color="#64748B",
                fontsize=10.5,
                linespacing=1.6
            )
            self.figure.tight_layout()
            return self.figure

        x_indices = list(range(len(data_to_plot)))
        cpu_vals = data_to_plot["cpu_percent"].to_numpy(dtype=float)
        ram_vals = data_to_plot["ram_percent"].to_numpy(dtype=float)
        disk_vals = data_to_plot["disk_percent"].to_numpy(dtype=float)

        # 1. Đường CPU kèm vệt sáng mờ dưới chân đồ thị (Glow Area)
        ax.plot(
            x_indices, cpu_vals,
            label="CPU (%)", color=self.COLOR_CPU, linewidth=2.0, marker="o", markersize=3.5, antialiased=True
        )
        ax.fill_between(x_indices, cpu_vals, alpha=0.06, color=self.COLOR_CPU)

        # Đường trung bình trượt MA-5 của CPU
        if "cpu_smooth" in data_to_plot.columns and len(data_to_plot) >= 4:
            ax.plot(
                x_indices, data_to_plot["cpu_smooth"],
                label="CPU MA-5", color=self.COLOR_CPU_SMOOTH, linewidth=1.2, linestyle=":", alpha=0.9
            )

        # 2. Đường RAM
        ax.plot(
            x_indices, ram_vals,
            label="RAM (%)", color=self.COLOR_RAM, linewidth=2.0, marker="s", markersize=3.5, antialiased=True
        )
        ax.fill_between(x_indices, ram_vals, alpha=0.04, color=self.COLOR_RAM)

        # 3. Đường Disk
        ax.plot(
            x_indices, disk_vals,
            label="Disk (%)", color=self.COLOR_DISK, linewidth=1.6, linestyle="-.", alpha=0.85
        )

        # 4. Ngưỡng quá tải 80% & Đánh dấu điểm quá tải
        overloaded = data_to_plot[data_to_plot["cpu_percent"] > config.OVERLOAD_THRESHOLD]
        if not overloaded.empty:
            overload_x = list(overloaded.index)
            ax.scatter(
                overload_x, overloaded["cpu_percent"],
                color=self.COLOR_ALERT, s=40, zorder=5, label="Quá tải (>80%)"
            )

        ax.axhline(
            y=config.OVERLOAD_THRESHOLD,
            color=self.COLOR_ALERT,
            linestyle="--",
            linewidth=1.2,
            alpha=0.75,
            label=f"Ngưỡng cảnh báo ({int(config.OVERLOAD_THRESHOLD)}%)"
        )

        # Trục X hiển thị nhãn thời gian HH:MM:SS
        time_labels = [
            str(ts).split(" ")[-1] if " " in str(ts) else str(ts)
            for ts in data_to_plot["logged_at"]
        ]
        step = max(1, len(x_indices) // 8)
        tick_positions = x_indices[::step]
        tick_labels = [time_labels[i] for i in tick_positions]
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(tick_labels, rotation=15, fontsize=8, color=self.COLOR_SUBTEXT)

        ax.set_ylim(0, 105)
        ax.set_xlabel("Thời gian ghi nhận (HH:MM:SS)", labelpad=6)
        ax.set_ylabel("Mức độ sử dụng (%)", labelpad=6)

        title_suffix = "Toàn bộ hệ thống" if selected_pc == "Tất cả" else f"Máy: {selected_pc}"
        ax.set_title(f"Biểu đồ Hiệu năng Thời gian thực — {title_suffix}", fontsize=11, fontweight="bold", pad=10)
        ax.legend(
            loc="upper left",
            facecolor="#1A1C23",
            edgecolor=self.COLOR_SPINE,
            labelcolor=self.COLOR_TEXT,
            fontsize=8.5,
            ncol=3,
            framealpha=0.9
        )

        self.figure.tight_layout()
        return self.figure

    def plot_comparison(self, df_grouped: pd.DataFrame):
        """Vẽ biểu đồ cột so sánh tài nguyên trung bình giữa các máy tính"""
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        self._style_axes(ax)

        if df_grouped is None or df_grouped.empty:
            ax.text(
                0.5, 0.5,
                "Chưa có dữ liệu từ các máy tính để so sánh.",
                horizontalalignment="center",
                verticalalignment="center",
                transform=ax.transAxes,
                color="#64748B",
                fontsize=10.5
            )
            self.figure.tight_layout()
            return self.figure

        pcs = list(df_grouped["pc_name"])
        x = list(range(len(pcs)))
        width = 0.24

        bars_cpu = ax.bar([i - width for i in x], df_grouped["avg_cpu"], width, label="CPU TB (%)", color=self.COLOR_CPU, edgecolor="#059669", linewidth=0.5)
        bars_ram = ax.bar(x, df_grouped["avg_ram"], width, label="RAM TB (%)", color=self.COLOR_RAM, edgecolor="#0284C7", linewidth=0.5)
        bars_disk = ax.bar([i + width for i in x], df_grouped["avg_disk"], width, label="Disk TB (%)", color=self.COLOR_DISK, edgecolor="#D97706", linewidth=0.5)

        # Hiển thị số liệu % trên đầu mỗi cột
        for bars in (bars_cpu, bars_ram, bars_disk):
            for bar in bars:
                h = bar.get_height()
                ax.annotate(
                    f"{h:.1f}%",
                    xy=(bar.get_x() + bar.get_width() / 2, h),
                    xytext=(0, 3),
                    textcoords="offset points",
                    ha="center", va="bottom",
                    color=self.COLOR_TEXT, fontsize=8
                )

        ax.axhline(
            y=config.OVERLOAD_THRESHOLD,
            color=self.COLOR_ALERT,
            linestyle="--",
            linewidth=1.2,
            alpha=0.75,
            label=f"Ngưỡng quá tải ({int(config.OVERLOAD_THRESHOLD)}%)"
        )

        ax.set_xticks(x)
        ax.set_xticklabels(pcs, color=self.COLOR_TEXT, fontsize=9.5, fontweight="bold")
        ax.set_ylim(0, 112)
        ax.set_ylabel("Mức sử dụng trung bình (%)", labelpad=6)
        ax.set_title("So sánh Tài nguyên Trung bình Giữa các Máy", fontsize=11, fontweight="bold", pad=10)
        ax.legend(
            loc="upper right",
            facecolor="#1A1C23",
            edgecolor=self.COLOR_SPINE,
            labelcolor=self.COLOR_TEXT,
            fontsize=8.5,
            framealpha=0.9
        )

        self.figure.tight_layout()
        return self.figure
