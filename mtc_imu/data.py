"""读取采集 CSV（由 record_trial.py 生成），并建立以 IMU 时间戳为基准的时间轴。"""

from pathlib import Path

import numpy as np
import pandas as pd

ROW_COLUMNS = [f"right_row{i:02d}_sum" for i in range(1, 17)]
REQUIRED_COLUMNS = ["imu_timestamp_ms", "right_grf", "right_cop_y", "asZ(m/s^2)"]


def numeric(df, col):
    """取一列转为 float 数组，缺失值线性插值补齐。"""
    return pd.to_numeric(df[col], errors="coerce").interpolate(limit_direction="both").to_numpy(dtype=float)


def load_trial(path):
    """读取一次试验的 CSV，并检查算法所需列是否齐全。"""
    df = pd.read_csv(Path(path))
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    has_front_rear = {"right_front5_sum", "right_rear5_sum"} <= set(df.columns)
    has_rows = set(ROW_COLUMNS) <= set(df.columns)
    if not (has_front_rear or has_rows):
        missing.append("right_front5_sum/right_rear5_sum 或 right_row01_sum..right_row16_sum")
    if missing:
        raise ValueError(f"{path} 缺少列：{missing}")
    return df


def timebase(df):
    """用 IMU 自带时间戳（ms）生成相对时间 t（s），返回 (t, fs, dt_median)。"""
    imu_ms = numeric(df, "imu_timestamp_ms")
    t = (imu_ms - imu_ms[0]) / 1000.0
    dt = np.diff(t)
    dt = dt[(dt > 0) & np.isfinite(dt)]
    if dt.size == 0:
        raise ValueError("imu_timestamp_ms 无有效递增，无法确定采样率。")
    dt_med = float(np.median(dt))
    return t, 1.0 / dt_med, dt_med


def front_rear_sums(df):
    """返回鞋垫前 5 行、后 5 行压力和（第 1 行最靠脚尖，第 16 行最靠脚跟）。"""
    if {"right_front5_sum", "right_rear5_sum"} <= set(df.columns):
        return numeric(df, "right_front5_sum"), numeric(df, "right_rear5_sum")
    rows = np.column_stack([numeric(df, c) for c in ROW_COLUMNS])
    return rows[:, :5].sum(axis=1), rows[:, -5:].sum(axis=1)
