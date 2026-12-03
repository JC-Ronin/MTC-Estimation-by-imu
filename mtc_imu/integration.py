"""足平硬约束下，对导航系无重力竖直加速度 asZ 双积分得到脚趾竖直高度 z。

每个积分段 = 上一个足平段结束 → 下一个足平段开始前一帧：
1. asZ 先做 2 阶 Butterworth 低通；
2. 用上一个足平段内 asZ 的中位数作为本段加速度零偏并扣除；
3. 梯形积分得到速度，再按时间线性扣除末端速度，使下一次足平前 v_z=0（零速更新思想）；
4. 再次梯形积分得到 z，起点 z=0（足平高度）。
足平段内直接令 v_z=0、z=0。本方法不以周期末端 z 作为优化目标，也不做反向拟合，
末端 z 偏离 0 的程度可作为积分漂移大小的参考。
"""

import numpy as np

from .gait_events import butterworth_lowpass, runs


def integrate_height(t, asz, foot_flat, swing, fs, dt_med, lowpass_cutoff_hz):
    """返回 dict：z_cm / v_m_s / acc_m_s2（逐样本，未覆盖区间为 NaN）与 segments（逐段信息）。"""
    acc_f = butterworth_lowpass(asz, fs, lowpass_cutoff_hz, 2) if lowpass_cutoff_hz > 0 else asz.copy()

    n = len(t)
    z_cm = np.full(n, np.nan)
    v = np.full(n, np.nan)
    acc_out = np.full(n, np.nan)
    z_cm[foot_flat] = 0.0
    v[foot_flat] = 0.0
    acc_out[foot_flat] = 0.0

    ff_runs = runs(foot_flat)
    if not ff_runs:
        raise ValueError("未检测到足平区间，请检查鞋垫前/后 5 行阈值与数据。")

    segments = []
    for (ff_start, ff_end), (next_start, _) in zip(ff_runs[:-1], ff_runs[1:]):
        start, end = ff_end, next_start - 1
        if end <= start + 2:
            continue
        idx = np.arange(start, end + 1)
        seg_t = t[idx]
        seg_dt = np.diff(seg_t)
        seg_dt[seg_dt <= 0] = dt_med
        duration = max(float(seg_t[-1] - seg_t[0]), dt_med)

        bias = float(np.median(acc_f[ff_start:ff_end]))
        acc = acc_f[idx] - bias

        raw_v = np.r_[0.0, np.cumsum(0.5 * (acc[:-1] + acc[1:]) * seg_dt)]
        tau = (seg_t - seg_t[0]) / duration
        seg_v = raw_v - raw_v[-1] * tau
        seg_z_cm = np.r_[0.0, np.cumsum(0.5 * (seg_v[:-1] + seg_v[1:]) * seg_dt)] * 100.0

        z_cm[idx] = seg_z_cm
        v[idx] = seg_v
        acc_out[idx] = acc
        segments.append({
            "cycle": len(segments) + 1,
            "start_index": int(start),
            "end_index": int(end),
            "start_s": float(t[start]),
            "end_s": float(t[end]),
            "duration_s": duration,
            "foot_flat_bias_m_s2": bias,
            "raw_end_v_m_s": float(raw_v[-1]),
            "end_z_cm": float(seg_z_cm[-1]),
            "swing_fraction": float(np.mean(swing[idx])),
            # 以下为周期归一化所需的逐样本数据，不写入 CSV
            "_t_rel_s": seg_t - seg_t[0],
            "_z_cm": seg_z_cm,
            "_swing": swing[idx],
        })
    return {"z_cm": z_cm, "v_m_s": v, "acc_m_s2": acc_out, "segments": segments}
