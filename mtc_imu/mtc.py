"""周期归一化与 MTC 检测。

MTC 定义：摆动相（GRF=0）内，两个高于 mtc_min_peak_height_cm 的波峰之间的谷值。
PPT 中报告的 "MTC = 均值 ± 标准差" 取自 **所有周期平均曲线** 上的 MTC 点：
均值 = 平均曲线在该点的高度，标准差 = 各周期在同一归一化相位的标准差。
另外也输出逐周期 MTC 的统计量，方便对照。
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.signal import find_peaks


def find_mtc_index(y, swing_mask, min_peak_height_cm, peak_prominence_cm=None):
    """在 y 中找 MTC 谷值下标；找不到返回 None。

    取相邻两个合格波峰之间、且位于摆动相的最低点；若有多组相邻波峰，
    选 "两峰较低者 - 谷值" 最大的那一组。
    """
    y = np.asarray(y, dtype=float)
    if len(y) < 3:
        return None
    swing_mask = np.asarray(swing_mask, dtype=bool)
    kwargs = {"height": min_peak_height_cm, "distance": max(3, len(y) // 10)}
    if peak_prominence_cm is not None:
        kwargs["prominence"] = peak_prominence_cm
    peaks, _ = find_peaks(y, **kwargs)

    best_score, best_idx = -np.inf, None
    for p1, p2 in zip(peaks[:-1], peaks[1:]):
        if p2 <= p1 + 1:
            continue
        cand = np.arange(p1, p2 + 1)[swing_mask[p1:p2 + 1]]
        if len(cand) == 0:
            continue
        valley = int(cand[np.argmin(y[cand])])
        score = min(y[p1], y[p2]) - y[valley]
        if score > best_score:
            best_score, best_idx = score, valley
    return best_idx


@dataclass
class CycleResult:
    cycle_x: np.ndarray          # 归一化相位 0~100 %
    cycles_cm: np.ndarray        # (周期数, 点数) 各周期 z
    cycle_table: pd.DataFrame    # 逐周期信息与 MTC
    mean_cm: np.ndarray
    std_cm: np.ndarray
    mean_mtc_idx: object         # 平均曲线上的 MTC 下标，或 None

    @property
    def mtc_mean_mm(self):
        return np.nan if self.mean_mtc_idx is None else float(self.mean_cm[self.mean_mtc_idx] * 10)

    @property
    def mtc_std_mm(self):
        return np.nan if self.mean_mtc_idx is None else float(self.std_cm[self.mean_mtc_idx] * 10)

    @property
    def mtc_percent(self):
        return np.nan if self.mean_mtc_idx is None else float(self.cycle_x[self.mean_mtc_idx])


def normalize_cycles(segments, cfg):
    """把每个积分段重采样到 0~100 %，逐周期及在平均曲线上检测 MTC。"""
    x = np.linspace(0.0, 100.0, int(cfg.cycle_resample_points))
    rows, swing_rows, infos = [], [], []
    for seg in segments:
        if seg["duration_s"] < cfg.min_cycle_duration_s:
            continue
        seg_x = seg["_t_rel_s"] / seg["duration_s"] * 100.0
        z = np.interp(x, seg_x, seg["_z_cm"])
        swing = np.interp(x, seg_x, seg["_swing"].astype(float)) >= cfg.mtc_min_zero_grf_fraction
        idx = find_mtc_index(z, swing, cfg.mtc_min_peak_height_cm, cfg.mtc_peak_prominence_cm)
        rows.append(z)
        swing_rows.append(swing)
        info = {k: v for k, v in seg.items() if not k.startswith("_")}
        info.update({
            "mtc_valid": int(idx is not None),
            "mtc_percent": float(x[idx]) if idx is not None else np.nan,
            "mtc_mm": float(z[idx] * 10) if idx is not None else np.nan,
        })
        infos.append(info)

    if not rows:
        nan = np.full(len(x), np.nan)
        return CycleResult(x, np.empty((0, len(x))), pd.DataFrame(infos), nan, nan, None)

    mat = np.vstack(rows)
    mean, std = mat.mean(axis=0), mat.std(axis=0)
    mean_swing = np.vstack(swing_rows).mean(axis=0) >= cfg.mtc_min_zero_grf_fraction
    mean_idx = find_mtc_index(mean, mean_swing, cfg.mtc_min_peak_height_cm, cfg.mtc_peak_prominence_cm)
    return CycleResult(x, mat, pd.DataFrame(infos), mean, std, mean_idx)
