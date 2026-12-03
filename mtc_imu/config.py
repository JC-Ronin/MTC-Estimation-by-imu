"""MTC 估计的全部可调参数。默认值即 PPT 结果所用参数（原 03-05_plot_cop_y_z_config.json）。"""

import json
import warnings
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Optional


@dataclass
class MTCConfig:
    # ---- 鞋垫：摆动相判定 ----
    grf_threshold: float = 500.0            # right_grf 小于该值视为摆动相（GRF=0 区域）

    # ---- 鞋垫：足平（foot flat）判定 ----
    foot_flat_front5_threshold: float = 500.0   # 前 5 行（靠脚尖）压力和需大于该值
    foot_flat_rear5_threshold: float = 500.0    # 后 5 行（靠脚跟）压力和需大于该值
    foot_flat_min_duration_s: float = 0.08      # 短于该时长的足平段丢弃
    foot_flat_fill_gap_s: float = 0.04          # 足平段内短于该时长的断口补齐

    # ---- IMU 积分 ----
    asz_lowpass_cutoff_hz: float = 18.0     # asZ 积分前的 2 阶 Butterworth 低通截止频率，<=0 关闭

    # ---- 周期归一化与 MTC 检测 ----
    cycle_resample_points: int = 101        # 每个周期重采样点数（0~100%）
    min_cycle_duration_s: float = 0.4       # 短于该时长的周期丢弃
    mtc_min_peak_height_cm: float = 1.0     # MTC 谷值两侧的两个波峰都必须高于该高度
    mtc_peak_prominence_cm: Optional[float] = None  # 可选：find_peaks 的 prominence，None 表示不限制
    mtc_min_zero_grf_fraction: float = 1.0  # 重采样点内摆动相样本占比 >= 该值才算 GRF=0 区域

    # ---- 仅用于画图的 COP-Y 显示 ----
    cop_lowpass_cutoff_hz: float = 6.0
    cop_lowpass_order: int = 4

    @classmethod
    def from_json(cls, path):
        """读取 JSON 配置；只覆盖文件中出现的键，未知键给出警告。"""
        with Path(path).open("r", encoding="utf-8") as f:
            loaded = json.load(f)
        # 兼容旧脚本配置文件的键名
        if "asZ_lowpass_cutoff_hz" in loaded:
            loaded.setdefault("asz_lowpass_cutoff_hz", loaded.pop("asZ_lowpass_cutoff_hz"))
        names = {f.name for f in fields(cls)}
        unknown = sorted(k for k in loaded if k not in names and not k.startswith("_"))
        if unknown:
            warnings.warn(f"配置文件中以下键未被使用：{unknown}")
        return cls(**{k: v for k, v in loaded.items() if k in names})

    def to_dict(self):
        return asdict(self)
