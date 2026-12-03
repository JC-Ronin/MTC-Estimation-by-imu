"""用解析可知的合成步态检验整条流程：已知脚趾轨迹 → 求二阶导当作 asZ → 估计 MTC 应还原真值。"""

import unittest

import numpy as np
import pandas as pd

from mtc_imu import MTCConfig, estimate_mtc
from mtc_imu.gait_events import clean_mask

FS = 200.0
FLAT_S, SEG_S, EDGE_S = 0.4, 0.8, 0.1      # 足平时长 / 足平间积分段时长 / 蹬离与触地时长
A_CM, C_CM = 5.0, 1.0                       # 轨迹 z = A·sin⁴(2πτ) + C·sin⁴(πτ)，τ=0.5 处谷值 = C


def toe_height_cm(tau):
    return A_CM * np.sin(2 * np.pi * tau) ** 4 + C_CM * np.sin(np.pi * tau) ** 4


def _d2_sin4(k, tau):
    s, c = np.sin(k * tau), np.cos(k * tau)
    return 4 * k ** 2 * s ** 2 * (3 * c ** 2 - s ** 2)


def toe_acc_m_s2(tau):
    # z 对 t 的二阶导（段首尾加速度、速度均为 0）：d²/dτ² 再除以 SEG_S²，cm → m
    return (A_CM * _d2_sin4(2 * np.pi, tau) + C_CM * _d2_sin4(np.pi, tau)) / SEG_S ** 2 / 100.0


def synthetic_trial(n_cycles=6, bias=0.15):
    n_flat, n_seg, n_edge = int(FLAT_S * FS), int(SEG_S * FS), int(EDGE_S * FS)
    parts = {k: [] for k in ("grf", "front5", "rear5", "asz")}

    def add(grf, front5, rear5, asz):
        for k, v in zip(parts, (grf, front5, rear5, asz)):
            parts[k].append(np.asarray(v, dtype=float))

    for _ in range(n_cycles):
        add(np.full(n_flat, 1600), np.full(n_flat, 800), np.full(n_flat, 800), np.zeros(n_flat))
        tau = np.arange(n_seg) / n_seg
        grf = np.zeros(n_seg)
        front5, rear5 = np.zeros(n_seg), np.zeros(n_seg)
        grf[:n_edge] = front5[:n_edge] = 1000          # 前掌蹬离
        grf[-n_edge:] = rear5[-n_edge:] = 1000         # 足跟触地
        add(grf, front5, rear5, toe_acc_m_s2(tau))
    add(np.full(n_flat, 1600), np.full(n_flat, 800), np.full(n_flat, 800), np.zeros(n_flat))

    cols = {k: np.concatenate(v) for k, v in parts.items()}
    n = len(cols["grf"])
    return pd.DataFrame({
        "imu_timestamp_ms": np.arange(n) * 1000.0 / FS + 12345,
        "right_grf": cols["grf"],
        "right_cop_y": np.where(cols["grf"] > 0, 7.0, 0.0),
        "right_front5_sum": cols["front5"],
        "right_rear5_sum": cols["rear5"],
        "asZ(m/s^2)": cols["asz"] + bias,     # 常值零偏应被足平段中位数扣除
    })


class PipelineTest(unittest.TestCase):
    def test_recovers_known_mtc(self):
        result = estimate_mtc(synthetic_trial(), MTCConfig())
        s = result.summary()
        self.assertEqual(s["cycles"], 6)
        self.assertEqual(s["valid_mtc_cycles"], 6)
        self.assertAlmostEqual(s["mtc_mean_curve_mm"], C_CM * 10, delta=2.0)
        self.assertAlmostEqual(s["mtc_phase_percent"], 50, delta=3)
        self.assertLess(s["end_z_abs_mean_mm"], 2.0)

        z = result.cycles.mean_cm
        x = result.cycles.cycle_x / 100
        self.assertLess(np.max(np.abs(z - toe_height_cm(x))), 0.3)   # 整条轨迹误差 < 3 mm

    def test_foot_flat_zeroed(self):
        result = estimate_mtc(synthetic_trial())
        ff = result.samples["foot_flat"].to_numpy(bool)
        self.assertTrue(np.all(result.samples["z_cm"].to_numpy()[ff] == 0))

    def test_clean_mask(self):
        m = np.array([0, 0, 1, 1, 1, 0, 1, 1, 1, 1, 0, 0, 0, 1, 0], bool)
        # 填补 ≤1 帧空隙、去掉 <3 帧的短段
        out = clean_mask(m, fs=100, min_duration_s=0.03, fill_gap_s=0.01)
        self.assertEqual(out.astype(int).tolist(), [0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
