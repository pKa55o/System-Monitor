import pandas as pd
import numpy as np
import config


class PerformanceAnalyzer:
    """Phân tích thống kê dữ liệu hiệu năng bằng NumPy và Pandas."""

    @staticmethod
    def calculate_summary(df: pd.DataFrame) -> dict:
        """
        Tính toán các chỉ số thống kê tổng hợp bằng NumPy và lọc sự kiện bằng Pandas.
        """
        if df is None or df.empty:
            return {
                "avg_cpu": 0.0,
                "avg_ram": 0.0,
                "avg_disk": 0.0,
                "std_cpu": 0.0,
                "max_cpu": 0.0,
                "latest_cpu": 0.0,
                "latest_ram": 0.0,
                "latest_disk": 0.0,
                "overloaded_count": 0,
                "total_samples": 0
            }

        cpu_arr = df["cpu_percent"].to_numpy(dtype=float)
        ram_arr = df["ram_percent"].to_numpy(dtype=float)
        disk_arr = df["disk_percent"].to_numpy(dtype=float)

        # Tính toán bằng NumPy
        avg_cpu = float(np.mean(cpu_arr))
        avg_ram = float(np.mean(ram_arr))
        avg_disk = float(np.mean(disk_arr))
        std_cpu = float(np.std(cpu_arr))
        max_cpu = float(np.max(cpu_arr))

        latest_cpu = float(cpu_arr[-1])
        latest_ram = float(ram_arr[-1])
        latest_disk = float(disk_arr[-1])

        # Lọc các bản ghi vượt ngưỡng quá tải (> 80%) bằng Pandas
        overloaded_df = df[df["cpu_percent"] > config.OVERLOAD_THRESHOLD]
        overloaded_count = int(len(overloaded_df))

        return {
            "avg_cpu": round(avg_cpu, 1),
            "avg_ram": round(avg_ram, 1),
            "avg_disk": round(avg_disk, 1),
            "std_cpu": round(std_cpu, 1),
            "max_cpu": round(max_cpu, 1),
            "latest_cpu": round(latest_cpu, 1),
            "latest_ram": round(latest_ram, 1),
            "latest_disk": round(latest_disk, 1),
            "overloaded_count": overloaded_count,
            "total_samples": int(len(df))
        }

    @staticmethod
    def calculate_rolling_average(df: pd.DataFrame, window: int = 5) -> pd.DataFrame:
        """
        Tính đường trung bình trượt (Moving Average) bằng Pandas để làm mượt chuỗi thời gian.
        """
        if df is None or df.empty:
            return df

        df_sorted = df.copy().reset_index(drop=True)
        df_sorted["cpu_smooth"] = df_sorted["cpu_percent"].rolling(window=window, min_periods=1).mean().round(1)
        df_sorted["ram_smooth"] = df_sorted["ram_percent"].rolling(window=window, min_periods=1).mean().round(1)
        df_sorted["disk_smooth"] = df_sorted["disk_percent"].rolling(window=window, min_periods=1).mean().round(1)
        return df_sorted

    @staticmethod
    def prepare_timeline_series(df: pd.DataFrame, selected_pc: str = "Tất cả", limit: int = config.HISTORY_LIMIT) -> pd.DataFrame:
        """
        Chuẩn bị chuỗi dữ liệu thời gian thực (Time-Series) để vẽ biểu đồ đường:
        - Nếu chọn 1 máy cụ thể: lấy `limit` điểm đo mới nhất của máy đó.
        - Nếu chọn 'Tất cả' và có nhiều máy cùng gửi: gộp trung bình theo từng mốc thời gian (`logged_at`)
          để đường biểu diễn phản ánh đúng tải trung bình toàn phòng máy tại mỗi giây, tránh hiện tượng
          răng cưa do xen kẽ dòng của các máy khác nhau.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=["logged_at", "cpu_percent", "ram_percent", "disk_percent"])

        if selected_pc and selected_pc != "Tất cả":
            sub = df[df["pc_name"] == selected_pc].tail(limit).copy()
            return PerformanceAnalyzer.calculate_rolling_average(sub, window=5)

        unique_pcs = df["pc_name"].nunique()
        if unique_pcs <= 1:
            sub = df.tail(limit).copy()
            return PerformanceAnalyzer.calculate_rolling_average(sub, window=5)

        # Gộp theo nhãn thời gian để tính trung bình toàn hệ thống tại mỗi nhịp thời gian
        timeline_df = (
            df.groupby("logged_at", as_index=False)
            .agg(
                cpu_percent=("cpu_percent", "mean"),
                ram_percent=("ram_percent", "mean"),
                disk_percent=("disk_percent", "mean")
            )
            .sort_values(by="logged_at", ascending=True)
            .tail(limit)
            .reset_index(drop=True)
        )
        timeline_df["cpu_percent"] = timeline_df["cpu_percent"].round(1)
        timeline_df["ram_percent"] = timeline_df["ram_percent"].round(1)
        timeline_df["disk_percent"] = timeline_df["disk_percent"].round(1)
        return PerformanceAnalyzer.calculate_rolling_average(timeline_df, window=5)

    @staticmethod
    def group_by_pc(df: pd.DataFrame) -> pd.DataFrame:
        """
        Nhóm dữ liệu theo từng máy tính (groupby) để so sánh mức tiêu thụ tài nguyên.
        """
        if df is None or df.empty:
            return pd.DataFrame(columns=["pc_name", "avg_cpu", "max_cpu", "avg_ram", "avg_disk", "samples"])

        grouped = (
            df.groupby("pc_name", as_index=False)
            .agg(
                avg_cpu=("cpu_percent", "mean"),
                max_cpu=("cpu_percent", "max"),
                avg_ram=("ram_percent", "mean"),
                avg_disk=("disk_percent", "mean"),
                samples=("id", "count")
            )
            .sort_values(by="pc_name")
            .reset_index(drop=True)
        )

        grouped["avg_cpu"] = grouped["avg_cpu"].round(1)
        grouped["max_cpu"] = grouped["max_cpu"].round(1)
        grouped["avg_ram"] = grouped["avg_ram"].round(1)
        grouped["avg_disk"] = grouped["avg_disk"].round(1)
        return grouped
