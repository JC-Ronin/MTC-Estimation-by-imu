"""采集界面：实时显示 GRF / COP-Y / IMU 角度，点“开始”录制，点“结束并保存数据”输入后缀后存 CSV。"""

import csv
import json
import re
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from .devices import ImuBleReader, InsoleSerialReader, SharedState
from .protocol import CSV_COLUMNS


def load_recorder_config(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def sanitize_suffix(text):
    text = (text or "").strip()
    if not text:
        return "record"
    text = re.sub(r'[<>:"/\\|?*\s]+', "_", text)
    return text.strip("._") or "record"


def save_rows(rows, save_dir, suffix):
    """保存为 `年月日-时分_后缀.csv`（utf-8-sig，Excel 可直接打开）。"""
    save_dir = Path(save_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    path = save_dir / f"{datetime.now().strftime('%y%m%d-%H%M')}_{sanitize_suffix(suffix)}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return path, len(rows)


class RecordApp:
    def __init__(self, root, cfg, save_dir):
        self.root, self.cfg, self.save_dir = root, cfg, save_dir
        self.state = SharedState()
        self.insole = None
        self.imu = None
        self.root.title("IMU + Right Insole Recorder")
        self.root.geometry("520x280")
        self._create_widgets()
        self._update_display()
        self._start_devices()

    def _create_widgets(self):
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill=tk.BOTH, expand=True)
        values = ttk.Frame(main)
        values.pack(fill=tk.BOTH, expand=True)

        font = ("Arial", 12)
        self.grf_label = ttk.Label(values, text="Right GRF: 0.00", font=font)
        self.cop_label = ttk.Label(values, text="Right COP-Y: 0.00", font=font)
        self.angle_label = ttk.Label(values, text="Angle XYZ: 0.00, 0.00, 0.00 deg", font=font)
        self.elapsed_label = ttk.Label(values, text="Recorded time: 0.00 s", font=font)
        self.frames_label = ttk.Label(values, text="Frames: 0", font=font)
        self.status_label = ttk.Label(values, text="IMU: not connected", font=("Arial", 10))
        for w in (self.grf_label, self.cop_label, self.angle_label,
                  self.elapsed_label, self.frames_label, self.status_label):
            w.pack(anchor=tk.W, pady=3)

        buttons = ttk.Frame(main)
        buttons.pack(fill=tk.X, pady=(12, 0))
        self.start_button = ttk.Button(buttons, text="开始", command=self.start_recording)
        self.stop_button = ttk.Button(buttons, text="结束并保存数据", command=self.stop_and_save, state=tk.DISABLED)
        self.start_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 8))
        self.stop_button.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(8, 0))

    def _start_devices(self):
        errors = []
        ins = self.cfg["insole"]
        try:
            self.insole = InsoleSerialReader(self.state, ins["port"], ins["baudrate"], ins.get("side", "right"))
            self.insole.start()
        except Exception as exc:
            errors.append(f"Insole {ins['port']}: {exc}")
        try:
            self.imu = ImuBleReader(self.state, self.cfg["imu"])
            self.imu.start()
        except Exception as exc:
            errors.append(f"IMU: {exc}")
        if errors:
            messagebox.showwarning("Device warning", "\n".join(errors))

    def _update_display(self):
        st = self.state
        with st.lock:
            s = dict(st.latest)
            recording, start_perf, n = st.recording, st.start_perf, len(st.rows)
        ax, ay, az = s["angle"]
        elapsed = time.perf_counter() - start_perf if recording and start_perf else 0.0
        self.grf_label.config(text=f"Right GRF: {s['right_grf']:.2f}")
        self.cop_label.config(text=f"Right COP-Y: {s['right_cop_y']:.2f}")
        self.angle_label.config(text=f"Angle XYZ: {ax:.2f}, {ay:.2f}, {az:.2f} deg")
        self.elapsed_label.config(text=f"Recorded time: {elapsed:.2f} s")
        self.frames_label.config(text=f"Frames: {n}")
        self.status_label.config(text=f"IMU: {s['imu_status']}")
        self.root.after(100, self._update_display)

    def start_recording(self):
        self.state.start_recording()
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)

    def stop_and_save(self):
        rows = self.state.stop_recording()
        self.start_button.config(state=tk.NORMAL)
        self.stop_button.config(state=tk.DISABLED)
        suffix = simpledialog.askstring("保存文件", "请输入文件名后缀：", initialvalue="trial", parent=self.root)
        if suffix is None:
            return
        try:
            path, count = save_rows(rows, self.save_dir, suffix)
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc))
            return
        messagebox.showinfo("保存成功", f"已保存 {count} 帧数据：\n{path}")

    def close(self):
        self.state.stop_recording()
        if self.imu:
            self.imu.stop()
        if self.insole:
            self.insole.stop()
        self.root.destroy()


def run(config_path, save_dir=None):
    cfg = load_recorder_config(config_path)
    if save_dir is None:
        save_dir = Path(config_path).resolve().parents[1] / cfg.get("save_dir", "data")
    root = tk.Tk()
    app = RecordApp(root, cfg, save_dir)
    root.protocol("WM_DELETE_WINDOW", app.close)
    root.mainloop()
