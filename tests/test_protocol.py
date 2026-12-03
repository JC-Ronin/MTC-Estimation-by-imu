"""采集协议解析测试（不需要硬件）。"""

import struct
import unittest

import numpy as np

from mtc_imu.recorder.protocol import (SCALE_ACC, SCALE_ANGLE, build_imu_config_packet, grf_cop,
                                       insole_matrix, parse_imu_packet)


class ImuPacketTest(unittest.TestCase):
    def test_parse_angle_and_nav_acc(self):
        ctl = 0x0040 | 0x0100 | 0x0200        # 欧拉角 + 步数(跳过) + 导航系加速度
        buf = bytes([0x11, ctl & 0xFF, ctl >> 8]) + struct.pack("<I", 4321)
        buf += struct.pack("<hhh", 100, -200, 300)          # angle
        buf += struct.pack("<IB", 7, 1)                     # steps + state
        buf += struct.pack("<hhh", 10, 20, -2048)           # asX/asY/asZ
        d = parse_imu_packet(buf)
        self.assertEqual(d["imu_timestamp_ms"], 4321)
        self.assertEqual(d["imu_ctl_hex"], "0x0340")
        self.assertAlmostEqual(d["angleY(deg)"], -200 * SCALE_ANGLE)
        self.assertAlmostEqual(d["asZ(m/s^2)"], -2048 * SCALE_ACC)
        self.assertIsNone(d["aX(m/s^2)"])

    def test_non_data_packet(self):
        self.assertIsNone(parse_imu_packet(bytes([0x12, 0, 0, 0, 0, 0, 0])))
        self.assertIsNone(parse_imu_packet(bytes([0x11, 0x40])))

    def test_config_packet(self):
        cfg = {"static_threshold_dm": 5, "static_zero_speed_cm": 255, "dynamic_zero_speed_cm": 0,
               "barometer_filter": 1, "compass_fusion_on": 0, "report_hz": 200, "gyro_filter": 1,
               "accel_filter": 1, "mag_filter": 5, "report_tag": "0x0FFF"}
        self.assertEqual(build_imu_config_packet(cfg),
                         bytes([0x12, 5, 255, 0, 2, 200, 1, 1, 5, 0xFF, 0x0F]))


class InsoleTest(unittest.TestCase):
    def test_matrix_shape_and_cop_orientation(self):
        raw = np.zeros((4, 28), dtype=np.uint16)
        m = insole_matrix(raw, "right")
        self.assertEqual(m.shape, (16, 7))

        toe = np.zeros((16, 7)); toe[0, 3] = 100       # 第 1 行 = 脚尖
        heel = np.zeros((16, 7)); heel[15, 3] = 100    # 第 16 行 = 脚跟
        self.assertEqual(grf_cop(toe)[2], 15.0)
        self.assertEqual(grf_cop(heel)[2], 0.0)
        self.assertEqual(grf_cop(np.zeros((16, 7))), (0.0, 0.0, 0.0))

    def test_matrix_is_permutation(self):
        raw = np.arange(112, dtype=np.uint16).reshape(4, 28)
        m = insole_matrix(raw, "right")
        self.assertEqual(sorted(m.ravel().tolist()), list(range(112)))
        np.testing.assert_array_equal(insole_matrix(raw, "left"), np.fliplr(m))


if __name__ == "__main__":
    unittest.main()
