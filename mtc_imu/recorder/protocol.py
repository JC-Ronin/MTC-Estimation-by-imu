"""采集协议解析：IM948 蓝牙 IMU 数据包、足底压力鞋垫帧（纯函数，便于单元测试）。"""

import struct

import numpy as np

# IMU 上报内容位掩码（与厂家示例 imu_send_recv.py 一致）
#   0x0001 机体系无重力加速度 aX/aY/aZ    0x0002 机体系含重力加速度 Ax/Ay/Az
#   0x0004 角速度 Gx/Gy/Gz                0x0008 磁场
#   0x0010 温度+气压+高度                 0x0020 四元数
#   0x0040 欧拉角 angleX/Y/Z              0x0080 位移
#   0x0100 步数+运动状态                  0x0200 导航系无重力加速度 asX/asY/asZ（MTC 用 asZ）
#   0x0400 ADC                            0x0800 GPIO
SCALE_ACC = 0.00478515625
SCALE_GYRO = 0.06103515625
SCALE_ANGLE = 0.0054931640625

IMU_COLUMNS = [
    "aX(m/s^2)", "aY(m/s^2)", "aZ(m/s^2)",
    "Ax(m/s^2)", "Ay(m/s^2)", "Az(m/s^2)",
    "Gx(deg/s)", "Gy(deg/s)", "Gz(deg/s)",
    "angleX(deg)", "angleY(deg)", "angleZ(deg)",
    "asX(m/s^2)", "asY(m/s^2)", "asZ(m/s^2)",
]
CSV_COLUMNS = [
    "time_rel_s", "imu_timestamp_ms", "imu_ctl_hex", "imu_packet_len",
    "right_cop_y", "right_grf", "right_front5_sum", "right_rear5_sum",
    *[f"right_row{i:02d}_sum" for i in range(1, 17)],
    *IMU_COLUMNS,
]

# 按位掩码顺序：(位, 字节数, 写入的列名或 None 表示跳过, 比例系数)
_FIELDS = [
    (0x0001, 6, IMU_COLUMNS[0:3], SCALE_ACC),
    (0x0002, 6, IMU_COLUMNS[3:6], SCALE_ACC),
    (0x0004, 6, IMU_COLUMNS[6:9], SCALE_GYRO),
    (0x0008, 6, None, None),
    (0x0010, 8, None, None),
    (0x0020, 8, None, None),
    (0x0040, 6, IMU_COLUMNS[9:12], SCALE_ANGLE),
    (0x0080, 6, None, None),
    (0x0100, 5, None, None),
    (0x0200, 6, IMU_COLUMNS[12:15], SCALE_ACC),
    (0x0400, 2, None, None),
    (0x0800, 1, None, None),
]


def parse_imu_packet(buf):
    """解析 IM948 0x11 主动上报包，返回 dict；非数据包返回 None。"""
    if len(buf) < 7 or buf[0] != 0x11:
        return None
    ctl = buf[1] | (buf[2] << 8)
    data = {
        "imu_timestamp_ms": struct.unpack_from("<I", buf, 3)[0],
        "imu_ctl_hex": f"0x{ctl:04X}",
        "imu_packet_len": len(buf),
        **{c: None for c in IMU_COLUMNS},
    }
    offset = 7
    for bit, size, cols, scale in _FIELDS:
        if not (ctl & bit) or offset + size > len(buf):
            continue
        if cols:
            for k, col in enumerate(cols):
                data[col] = struct.unpack_from("<h", buf, offset + 2 * k)[0] * scale
        offset += size
    return data


def build_imu_config_packet(cfg):
    """生成 0x12 参数设置指令（上报频率、零速阈值、滤波系数、订阅内容等）。"""
    tag = int(cfg["report_tag"], 16) if isinstance(cfg["report_tag"], str) else int(cfg["report_tag"])
    return bytes([
        0x12,
        cfg["static_threshold_dm"],
        cfg["static_zero_speed_cm"],
        cfg["dynamic_zero_speed_cm"],
        ((cfg["barometer_filter"] & 0x03) << 1) | (cfg["compass_fusion_on"] & 1),
        cfg["report_hz"],
        cfg["gyro_filter"],
        cfg["accel_filter"],
        cfg["mag_filter"],
        tag & 0xFF,
        (tag >> 8) & 0xFF,
    ])


def insole_matrix(raw_4x28, side="right"):
    """把鞋垫 4×28 原始帧重排为 16 行 × 7 列：第 1 行最靠脚尖，第 16 行最靠脚跟。"""
    resh = raw_4x28.T.flatten(order="F").reshape((7, 16), order="F")
    matrix = np.flipud(np.fliplr(resh).T)
    return np.fliplr(matrix) if side == "left" else matrix


def grf_cop(matrix):
    """返回 (GRF, COP-X, COP-Y)。COP-Y 用反向行坐标：脚跟小（0）、脚尖大（15）。"""
    grf = float(np.sum(matrix))
    if grf <= 0:
        return 0.0, 0.0, 0.0
    rows, cols = matrix.shape
    r = np.arange(rows, dtype=float)[:, None]
    c = np.arange(cols, dtype=float)[None, :]
    return grf, float(np.sum(c * matrix) / grf), float(np.sum((rows - 1 - r) * matrix) / grf)
