"""结果绘图。图中文字用英文，避免不同电脑缺中文字体导致乱码。"""

from pathlib import Path

import matplotlib.pyplot as plt

MEAN_COLOR = "#7b4fb3"
CYCLE_COLOR = "#8a8f98"
FF_COLOR = "#2a9d8f"


def plot_overview(result):
    """三联图：GRF / COP-Y / 脚趾竖直高度 z（阴影 = 足平区间）。"""
    s = result.samples
    cfg = result.config
    t = s["time_s"].to_numpy()
    ff = s["foot_flat"].to_numpy(bool)

    fig, axes = plt.subplots(3, 1, figsize=(13, 8), sharex=True)
    fig.suptitle(f"{_name(result)}  |  right insole GRF, COP-Y and IMU toe height")

    axes[0].plot(t, s["right_grf"], color="#2e7d32", lw=1.0)
    axes[0].axhline(cfg.grf_threshold, color="black", ls="--", lw=0.8)
    axes[0].set_ylabel("GRF (raw sum)")
    axes[0].set_title(f"GRF  (dashed: swing threshold {cfg.grf_threshold:g})", fontsize=10)

    axes[1].plot(t, s["right_cop_y"], color="#1f77b4", lw=0.8, alpha=0.45, label="COP-Y")
    axes[1].plot(t, s["right_cop_y_lowpass"], color="#e76f51", lw=1.4, label="COP-Y low-pass")
    axes[1].set_ylabel("COP-Y (row)")
    axes[1].set_title("COP-Y  (0 = heel, 15 = toe; set to 0 in swing)", fontsize=10)
    axes[1].legend(loc="upper right", fontsize=8)

    axes[2].plot(t, s["z_cm"] * 10, color="#c0392b", lw=1.0)
    axes[2].set_ylabel("Toe height z (mm)")
    axes[2].set_xlabel("Time (s)")
    axes[2].set_title("z from foot-flat-constrained double integration of asZ  (shaded: foot flat)", fontsize=10)

    for ax in axes:
        ax.fill_between(t, 0, 1, where=ff, transform=ax.get_xaxis_transform(),
                        color=FF_COLOR, alpha=0.12, lw=0)
        ax.grid(True, alpha=0.3)
        ax.margins(x=0)
    fig.tight_layout()
    return fig


def plot_cycles(result):
    """上：各周期 z 曲线与逐周期 MTC 点；下：均值 ± 标准差及平均曲线上的 MTC（PPT 同款）。"""
    c = result.cycles
    x = c.cycle_x
    summary = result.summary()

    fig, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)
    fig.suptitle(f"{_name(result)}  |  foot-flat-to-foot-flat cycles "
                 f"(n = {summary['cycles']}, valid MTC = {summary['valid_mtc_cycles']})")

    if len(c.cycles_cm):
        for row, (_, info) in zip(c.cycles_cm * 10, c.cycle_table.iterrows()):
            axes[0].plot(x, row, color=CYCLE_COLOR, lw=0.8, alpha=0.6)
            if info["mtc_valid"]:
                i = int(round(info["mtc_percent"] / 100 * (len(x) - 1)))
                axes[0].plot(x[i], row[i], "o", ms=4, color="black")

        mean, std = c.mean_cm * 10, c.std_cm * 10
        axes[1].fill_between(x, mean - std, mean + std, color=MEAN_COLOR, alpha=0.2, lw=0, label="mean ± std")
        axes[1].plot(x, mean, color=MEAN_COLOR, lw=2.0, label="mean")
        if c.mean_mtc_idx is not None:
            i = c.mean_mtc_idx
            axes[1].plot(x[i], mean[i], "o", ms=7, color="black")
            axes[1].annotate(f"MTC {c.mtc_mean_mm:.1f} ± {c.mtc_std_mm:.1f} mm  @ {x[i]:.0f}%",
                             xy=(x[i], mean[i]), xytext=(x[i] - 30, mean[i] + 35),
                             arrowprops={"arrowstyle": "->", "lw": 0.8})
        axes[1].legend(loc="upper left")
    else:
        for ax in axes:
            ax.text(0.5, 0.5, "No valid cycles", transform=ax.transAxes, ha="center")

    axes[0].set_title("Each cycle (start = end of foot flat, z = 0); dots = per-cycle MTC", fontsize=10)
    axes[0].set_ylabel("Toe height z (mm)")
    axes[1].set_title("Mean ± std; MTC = valley between the two swing peaks of the mean curve", fontsize=10)
    axes[1].set_ylabel("Toe height z (mm)")
    axes[1].set_xlabel("Normalized cycle (%)")
    for ax in axes:
        ax.axhline(0, color="black", lw=0.6)
        ax.grid(True, alpha=0.3)
        ax.margins(x=0)
    fig.tight_layout()
    return fig


def _name(result):
    return Path(result.source).name
