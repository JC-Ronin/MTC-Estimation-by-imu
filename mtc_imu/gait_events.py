"""由鞋垫数据识别步态事件：足平（foot flat）区间与摆动相（GRF=0）。"""

import numpy as np
from scipy.signal import butter, filtfilt


def runs(mask):
    """返回布尔序列中所有连续 True 段的 (start, end)，end 不含。"""
    x = np.asarray(mask, dtype=bool)
    edges = np.diff(np.r_[False, x, False].astype(int))
    return list(zip(np.where(edges == 1)[0], np.where(edges == -1)[0]))


def clean_mask(mask, fs, min_duration_s, fill_gap_s):
    """先补齐短于 fill_gap_s 的 False 断口，再丢弃短于 min_duration_s 的 True 段。"""
    x = np.asarray(mask, dtype=bool).copy()
    fill_n = max(1, int(round(fill_gap_s * fs)))
    min_n = max(1, int(round(min_duration_s * fs)))
    for s, e in runs(~x):
        if e - s <= fill_n:
            x[s:e] = True
    for s, e in runs(x):
        if e - s < min_n:
            x[s:e] = False
    return x


def foot_flat_mask(front5, rear5, fs, cfg):
    """足平：前 5 行和、后 5 行和同时大于阈值，即前脚掌与脚跟同时着地。"""
    raw = (front5 > cfg.foot_flat_front5_threshold) & (rear5 > cfg.foot_flat_rear5_threshold)
    return clean_mask(raw, fs, cfg.foot_flat_min_duration_s, cfg.foot_flat_fill_gap_s)


def butterworth_lowpass(x, fs, cutoff_hz, order):
    """零相位 Butterworth 低通；数据过短时退化为滑动平均。"""
    nyq = 0.5 * fs
    if cutoff_hz <= 0:
        raise ValueError("低通截止频率必须为正。")
    b, a = butter(order, min(cutoff_hz, nyq * 0.95) / nyq, btype="low")
    if len(x) <= 3 * max(len(a), len(b)):
        n = max(3, int(round(0.12 * fs)))
        return np.convolve(x, np.ones(n) / n, mode="same") if len(x) >= n else np.asarray(x, float).copy()
    return filtfilt(b, a, x)
