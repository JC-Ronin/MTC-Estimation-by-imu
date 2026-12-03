# -*- coding: utf-8 -*-
"""命令行：对一次采集的 CSV 估计 MTC。

示例：
    python scripts/estimate_mtc.py data/260815-2238_walk-foot-flat.csv
    python scripts/estimate_mtc.py data/xxx.csv --config configs/mtc_default.json --out-dir results --show
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtc_imu import MTCConfig, estimate_mtc, save_outputs  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="IMU + 足底压力鞋垫估计最小脚趾离地间隙（MTC）")
    ap.add_argument("csv", nargs="+", help="采集得到的 CSV，可一次传多个")
    ap.add_argument("--config", default=str(ROOT / "configs" / "mtc_default.json"), help="参数 JSON")
    ap.add_argument("--out-dir", default=str(ROOT / "results"), help="结果输出目录")
    ap.add_argument("--show", action="store_true", help="保存后弹出图窗")
    args = ap.parse_args()

    cfg = MTCConfig.from_json(args.config) if args.config else MTCConfig()
    for path in args.csv:
        result = estimate_mtc(path, cfg)
        files = save_outputs(result, args.out_dir)
        s = result.summary()
        print(f"\n=== {Path(path).name} ===")
        print(f"MTC（平均曲线，PPT 口径） = {s['mtc_mean_curve_mm']:.1f} ± {s['mtc_std_at_mean_mm']:.1f} mm"
              f"  @ {s['mtc_phase_percent']:.0f}% 周期")
        print(f"MTC（逐周期）           = {s['mtc_per_cycle_mean_mm']:.1f} ± {s['mtc_per_cycle_std_mm']:.1f} mm")
        print(f"周期数 {s['cycles']}，有效 MTC 周期 {s['valid_mtc_cycles']}，"
              f"周期末端 |z| 均值 {s['end_z_abs_mean_mm']:.1f} mm（漂移参考）")
        print(json.dumps({k: str(v) for k, v in files.items()}, ensure_ascii=False, indent=2))

    if args.show:
        import matplotlib.pyplot as plt
        plt.show()


if __name__ == "__main__":
    main()
