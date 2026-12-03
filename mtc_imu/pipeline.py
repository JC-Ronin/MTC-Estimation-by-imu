"""完整流程：读 CSV → 足平/摆动相识别 → asZ 足平约束积分 → 周期归一化 → MTC。"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import MTCConfig
from .data import front_rear_sums, load_trial, numeric, timebase
from .gait_events import butterworth_lowpass, foot_flat_mask, runs
from .integration import integrate_height
from .mtc import CycleResult, normalize_cycles


@dataclass
class TrialResult:
    source: str
    config: MTCConfig
    fs: float
    samples: pd.DataFrame        # 逐样本：时间、GRF、COP-Y、足平、asZ、v、z
    segments: pd.DataFrame       # 逐积分段（= 逐周期）信息
    cycles: CycleResult

    def summary(self):
        c = self.cycles
        table = c.cycle_table
        valid = table[table["mtc_valid"] == 1] if len(table) else table
        return {
            "source": self.source,
            "fs_hz": round(self.fs, 2),
            "rows": len(self.samples),
            "foot_flat_segments": len(runs(self.samples["foot_flat"].to_numpy(bool))),
            "cycles": len(table),
            "valid_mtc_cycles": len(valid),
            # PPT 口径：平均曲线上的 MTC
            "mtc_mean_curve_mm": round(c.mtc_mean_mm, 2),
            "mtc_std_at_mean_mm": round(c.mtc_std_mm, 2),
            "mtc_phase_percent": c.mtc_percent,
            # 逐周期口径
            "mtc_per_cycle_mean_mm": round(float(valid["mtc_mm"].mean()), 2) if len(valid) else np.nan,
            "mtc_per_cycle_std_mm": round(float(valid["mtc_mm"].std(ddof=0)), 2) if len(valid) else np.nan,
            # 漂移参考：周期末端（下一次足平前）z 的绝对值均值
            "end_z_abs_mean_mm": round(float(np.mean(np.abs(table["end_z_cm"])) * 10), 2) if len(table) else np.nan,
        }


def estimate_mtc(source, config=None):
    """source 可以是 CSV 路径或已读入的 DataFrame。"""
    cfg = config or MTCConfig()
    if isinstance(source, pd.DataFrame):
        df, name = source, "<DataFrame>"
    else:
        df, name = load_trial(source), str(source)

    t, fs, dt_med = timebase(df)
    grf = numeric(df, "right_grf")
    asz = numeric(df, "asZ(m/s^2)")
    front5, rear5 = front_rear_sums(df)
    swing = grf < cfg.grf_threshold
    ff = foot_flat_mask(front5, rear5, fs, cfg)

    integ = integrate_height(t, asz, ff, swing, fs, dt_med, cfg.asz_lowpass_cutoff_hz)
    cycles = normalize_cycles(integ["segments"], cfg)

    cop_y = numeric(df, "right_cop_y")
    cop_y[swing] = 0.0      # 摆动相 COP-Y 置 0，仅用于显示
    samples = pd.DataFrame({
        "time_s": t,
        "right_grf": grf,
        "right_cop_y": cop_y,
        "right_cop_y_lowpass": butterworth_lowpass(cop_y, fs, cfg.cop_lowpass_cutoff_hz, cfg.cop_lowpass_order),
        "right_front5_sum": front5,
        "right_rear5_sum": rear5,
        "swing": swing.astype(int),
        "foot_flat": ff.astype(int),
        "asZ_bias_removed_m_s2": integ["acc_m_s2"],
        "v_z_m_s": integ["v_m_s"],
        "z_cm": integ["z_cm"],
    })
    seg_table = pd.DataFrame([{k: v for k, v in s.items() if not k.startswith("_")} for s in integ["segments"]])
    return TrialResult(name, cfg, fs, samples, seg_table, cycles)


def save_outputs(result, out_dir, stem=None, figures=True):
    """把结果写到 out_dir，返回生成的文件路径列表。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = stem or Path(result.source).stem
    paths = {
        "samples": out_dir / f"{stem}_samples.csv",
        "cycles": out_dir / f"{stem}_cycles_mtc.csv",
        "summary": out_dir / f"{stem}_summary.json",
    }
    result.samples.to_csv(paths["samples"], index=False, encoding="utf-8-sig")
    result.cycles.cycle_table.to_csv(paths["cycles"], index=False, encoding="utf-8-sig")
    summary = {**result.summary(), "config": result.config.to_dict()}
    paths["summary"].write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=float), encoding="utf-8")

    if figures:
        from .plotting import plot_cycles, plot_overview  # 按需导入，纯计算时不依赖 matplotlib 后端
        paths["overview_png"] = out_dir / f"{stem}_overview.png"
        paths["cycles_png"] = out_dir / f"{stem}_cycles_mtc.png"
        plot_overview(result).savefig(paths["overview_png"], dpi=160)
        plot_cycles(result).savefig(paths["cycles_png"], dpi=160)
    return paths
