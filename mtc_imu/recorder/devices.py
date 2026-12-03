"""采集设备线程：串口足底压力鞋垫、蓝牙 IMU，以及二者共享的最新状态与录制缓存。

每收到一个 IMU 包就生成一行，并配上此刻鞋垫的最新 GRF / COP-Y / 行压力和；
因此 CSV 的行频率 = IMU 上报频率（默认 200 Hz）。
"""

import asyncio
import struct
import threading
import time

import numpy as np

from .protocol import CSV_COLUMNS, build_imu_config_packet, grf_cop, insole_matrix, parse_imu_packet

ROW_KEYS = [f"right_row{i:02d}_sum" for i in range(1, 17)]


def _char(value):
    """特征值：整数 handle（"0x0007" / 7）或 UUID 字符串。"""
    if isinstance(value, str) and value.lower().startswith("0x"):
        return int(value, 16)
    return value


class SharedState:
    """线程间共享的最新数据与录制缓存。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.latest = {
            "right_grf": 0.0, "right_cop_y": 0.0,
            "right_front5_sum": 0.0, "right_rear5_sum": 0.0,
            **{k: 0.0 for k in ROW_KEYS},
            "insole_ready": False, "imu_ready": False,
            "angle": (0.0, 0.0, 0.0), "imu_status": "not connected",
        }
        self.recording = False
        self.start_perf = None
        self.rows = []

    def start_recording(self):
        with self.lock:
            self.rows = []
            self.start_perf = time.perf_counter()
            self.recording = True

    def stop_recording(self):
        with self.lock:
            self.recording = False
            return list(self.rows)

    def set_status(self, text, imu_ready=None):
        with self.lock:
            self.latest["imu_status"] = text
            if imu_ready is not None:
                self.latest["imu_ready"] = imu_ready


class InsoleSerialReader:
    """读取鞋垫串口帧：0x3C 0xAA 0x55 + 区号(A~D) + 序号 + 28×uint16。序号变化即一整帧收齐。"""

    def __init__(self, state, port, baudrate, side="right"):
        self.state, self.port, self.baudrate, self.side = state, port, baudrate, side
        self.raw = np.zeros((4, 28), dtype=np.uint16)
        self.prev_seq = None
        self.ser = None
        self.running = False
        self.thread = threading.Thread(target=self._run, name=f"{side}-insole", daemon=True)

    def start(self):
        import serial  # 只在真正采集时需要 pyserial
        self.ser = serial.Serial(self.port, self.baudrate, timeout=1)
        self.ser.flush()
        self.running = True
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread.is_alive():
            self.thread.join(timeout=2.0)
        if self.ser and self.ser.is_open:
            self.ser.close()

    def _publish_frame(self):
        matrix = insole_matrix(self.raw, self.side)
        grf, _cop_x, cop_y = grf_cop(matrix)
        row_sums = matrix.sum(axis=1).astype(float)
        with self.state.lock:
            s = self.state.latest
            s["right_grf"], s["right_cop_y"] = grf, cop_y
            s["right_front5_sum"] = float(row_sums[:5].sum())
            s["right_rear5_sum"] = float(row_sums[-5:].sum())
            for key, value in zip(ROW_KEYS, row_sums):
                s[key] = float(value)
            s["insole_ready"] = True

    def _run(self):
        while self.running:
            try:
                b = self.ser.read(1)
                if not b or b[0] != 0x3C:
                    continue
                marker = self.ser.read(2)
                if len(marker) != 2 or marker[0] != 0xAA or marker[1] != 0x55:
                    continue
                head = self.ser.read(2)
                if len(head) != 2:
                    continue
                area, seq = head
                if self.prev_seq is not None and seq != self.prev_seq:
                    self._publish_frame()
                payload = self.ser.read(56)
                if len(payload) != 56:
                    continue
                row = area - 65  # 'A'..'D'
                if 0 <= row <= 3:
                    self.raw[row] = struct.unpack("<28H", payload)
                self.prev_seq = seq
            except Exception as exc:
                if self.running:
                    with self.state.lock:
                        self.state.latest["insole_ready"] = False
                    print(f"insole error: {exc}")
                time.sleep(0.1)


class ImuBleReader:
    """连接 IM948 蓝牙 IMU，写入参数后订阅主动上报。"""

    def __init__(self, state, imu_cfg):
        self.state, self.cfg = state, imu_cfg
        self.running = False
        self.thread = threading.Thread(target=lambda: asyncio.run(self._main()), name="imu-ble", daemon=True)

    def start(self):
        self.running = True
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread.is_alive():
            self.thread.join(timeout=5.0)

    async def _main(self):
        from bleak import BleakClient, BleakScanner  # 只在真正采集时需要 bleak

        self.state.set_status("scanning")
        device = await BleakScanner.find_device_by_address(self.cfg["ble_address"], cb={"use_bdaddr": False})
        if not device:
            self.state.set_status("not found")
            return

        def on_disconnect(_client):
            self.state.set_status("disconnected", imu_ready=False)
            self.running = False

        notify, write = _char(self.cfg["notify_char"]), _char(self.cfg["write_char"])
        try:
            async with BleakClient(device, disconnected_callback=on_disconnect) as client:
                self.state.set_status("connected")
                await client.start_notify(notify, self._on_packet)
                # 0x29 保持连接；0x46 关闭主动上报；0x12 写参数；0x19 开启主动上报
                for cmd in (bytes([0x29]), bytes([0x46]), build_imu_config_packet(self.cfg)):
                    await client.write_gatt_char(write, cmd)
                    await asyncio.sleep(0.2)
                await client.write_gatt_char(write, bytes([0x19]))
                self.state.set_status("streaming")
                while self.running and client.is_connected:
                    await asyncio.sleep(0.05)
                if client.is_connected:
                    await client.stop_notify(notify)
        except Exception as exc:
            self.state.set_status(f"error: {exc}", imu_ready=False)

    def _on_packet(self, _char, data):
        imu = parse_imu_packet(bytes(data))
        if not imu:
            return
        now = time.perf_counter()
        st = self.state
        with st.lock:
            s = st.latest
            s["imu_ready"] = True
            s["angle"] = tuple(imu[c] or 0.0 for c in ("angleX(deg)", "angleY(deg)", "angleZ(deg)"))
            if not st.recording or st.start_perf is None:
                return
            row = {"time_rel_s": now - st.start_perf}
            for col in CSV_COLUMNS:
                if col in imu:
                    row[col] = imu[col]
                elif col in s:
                    row[col] = s[col]
            st.rows.append(row)
