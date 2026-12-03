# -*- coding: utf-8 -*-
"""打开采集界面：右脚足底压力鞋垫（串口）+ IM948 蓝牙 IMU（贴在鞋尖）。

示例：
    python scripts/record_trial.py
    python scripts/record_trial.py --config configs/recorder.json --save-dir data
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtc_imu.recorder.app import run  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="IMU + 足底压力鞋垫同步采集")
    ap.add_argument("--config", default=str(ROOT / "configs" / "recorder.json"), help="采集参数 JSON")
    ap.add_argument("--save-dir", default=None, help="CSV 保存目录（默认 data/）")
    args = ap.parse_args()
    run(args.config, args.save_dir)


if __name__ == "__main__":
    main()
