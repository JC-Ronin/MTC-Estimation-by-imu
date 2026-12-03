# MTC-Estimation-by-imu

用 **一个贴在鞋尖的 IMU + 足底压力鞋垫** 估计步行时的 **最小脚趾离地间隙（Minimum Toe Clearance, MTC）**。

本仓库整理自 2026-08-20 大组会汇报中使用的方法（脚本版本 03-05），并在 PPT 原始数据上验证：重构后结果与原脚本 **逐样本完全一致**。

<p align="center"><img src="docs/images/example_cycles_mtc.png" width="720"></p>

---

## 1. 方法一句话

> 鞋垫判定 **足平（前脚掌和脚跟同时着地）** → 足平内令 **v = 0、z = 0** → 两次足平之间对 IMU **导航系无重力竖直加速度 asZ** 做 **零偏扣除 + 双积分**（末端速度线性归零）→ 得到每步脚趾高度曲线 → 归一化到 0–100 % → **摆动相内两个波峰之间的谷值即 MTC**。

详细步骤、公式和版本演进见 [docs/method.md](docs/method.md)。

## 2. 目录结构

```
MTC-Estimation-by-imu/
├── scripts/
│   ├── estimate_mtc.py      # ★ 分析：CSV → MTC（命令行入口）
│   └── record_trial.py      # 采集：IMU + 鞋垫同步录制界面
├── mtc_imu/                 # 算法包
│   ├── config.py            #   参数（MTCConfig）
│   ├── data.py              #   读 CSV、时间轴
│   ├── gait_events.py       #   足平 / 摆动相识别、低通滤波
│   ├── integration.py       #   足平约束下的 asZ 双积分
│   ├── mtc.py               #   周期归一化、MTC 检测
│   ├── pipeline.py          #   estimate_mtc() / save_outputs()
│   ├── plotting.py          #   结果图
│   └── recorder/            #   采集：协议解析、设备线程、Tk 界面
├── configs/
│   ├── mtc_default.json     # ★ PPT 所用分析参数
│   └── recorder.json        #   采集参数（串口号、IMU 蓝牙地址、上报频率…）
├── data/                    # 示例数据（PPT 所用）；自己采集的 CSV 也放这里（默认不入库），列说明见 data/README.md
├── docs/                    # 方法说明与示例图
└── tests/                   # 单元测试（合成步态 + 协议解析）
```

## 3. 安装

Python ≥ 3.8。

```bash
git clone git@github.com:JC-Ronin/MTC-Estimation-by-imu.git
cd MTC-Estimation-by-imu
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt   # 只做分析可只装 numpy pandas scipy matplotlib
```

自检（不需要任何数据和硬件）：

```bash
python -m unittest discover -s tests -t .
```

`test_pipeline` 用一条已知解析轨迹（真值 MTC = 10 mm）生成合成 asZ 和鞋垫信号，检验整条流程能把它还原出来（实测 10.1 mm）。

## 4. 使用示例：复现 PPT 结果

1. PPT 用的数据已随仓库提供：`data/260815-2238_walk-foot-flat.csv`（右脚，平地直线行走约 68 s）。
2. 运行：

```bash
python scripts/estimate_mtc.py data/260815-2238_walk-foot-flat.csv
```

3. 终端输出应为：

```
=== 260815-2238_walk-foot-flat.csv ===
MTC（平均曲线，PPT 口径） = 11.0 ± 10.2 mm  @ 46% 周期
MTC（逐周期）           = 5.2 ± 7.5 mm
周期数 34，有效 MTC 周期 33，周期末端 |z| 均值 12.6 mm（漂移参考）
```

4. `results/` 下生成：

| 文件 | 内容 |
|---|---|
| `*_cycles_mtc.png` | 上：每步脚趾高度曲线 + 逐周期 MTC 点；下：均值 ± 标准差及 MTC（即上面的图） |
| `*_overview.png` | 整段试验的 GRF / COP-Y / 脚趾高度 z，阴影为足平区间 |
| `*_cycles_mtc.csv` | 逐周期：起止时间、零偏、末端速度/高度、MTC 相位与高度 |
| `*_samples.csv` | 逐样本：足平、摆动相、去零偏 asZ、v_z、z |
| `*_summary.json` | 汇总指标 + 本次所用全部参数 |

<p align="center"><img src="docs/images/example_overview.png" width="720"></p>

其它用法：

```bash
# 一次分析多个文件，换参数文件 / 输出目录，并弹出图窗
python scripts/estimate_mtc.py data/a.csv data/b.csv --config configs/mtc_default.json --out-dir results/exp1 --show
```

在自己的 Python 代码里调用：

```python
from mtc_imu import MTCConfig, estimate_mtc, save_outputs

cfg = MTCConfig.from_json("configs/mtc_default.json")   # 或 MTCConfig(asz_lowpass_cutoff_hz=15)
res = estimate_mtc("data/260815-2238_walk-foot-flat.csv", cfg)
print(res.summary())                     # dict，含两种口径的 MTC
z = res.cycles.cycles_cm                 # (周期数, 101) 每步脚趾高度，单位 cm
table = res.cycles.cycle_table           # 逐周期 DataFrame
save_outputs(res, "results")
```

`estimate_mtc` 也可以直接传入 DataFrame（列要求见 [data/README.md](data/README.md)）。

## 5. 采集新数据

### 硬件

| 设备 | 说明 |
|---|---|
| IMU | IM948 蓝牙 IMU，**用魔术贴固定在右脚鞋尖上表面**（见下图），200 Hz 上报 |
| 鞋垫 | 右脚足底压力鞋垫，16 行 × 7 列，串口 460800 baud（第 1 行靠脚尖，第 16 行靠脚跟） |

<p align="center"><img src="docs/images/imu_on_toe.jpg" width="480"></p>

### 步骤

1. 改 `configs/recorder.json`：`insole.port`（设备管理器里看 COM 号）、`imu.ble_address`（IMU 蓝牙地址）。
2. `python scripts/record_trial.py`，界面显示 GRF / COP-Y / IMU 角度且 `IMU: streaming` 即连接成功。
3. **先静止站立 2–3 s**（让 IMU 姿态收敛、产生第一个足平段），点 **开始**，正常平地直线行走；结束时再静止站立，点 **结束并保存数据**，输入文件名后缀，CSV 保存到 `data/`。
4. `python scripts/estimate_mtc.py data/<文件名>.csv`。

采集注意：

- 行走时要有清晰的 **全脚掌着地** 阶段，否则检测不到足平，积分段会变长、漂移变大；先看 `*_overview.png` 的阴影（足平）是否每步都有。
- IMU 用的是芯片内部融合后的 **导航系** 加速度 `asZ`，贴歪一点问题不大，但要贴牢，不能晃。
- 鞋垫 `grf` 是原始值之和，阈值 500 针对这副鞋垫；换鞋垫/换人体重差别大时要按 overview 图调整阈值。

## 6. 参数（configs/mtc_default.json）

| 参数 | 默认 | 含义 |
|---|---|---|
| `grf_threshold` | 500 | GRF < 阈值视为摆动相（MTC 只在摆动相里找） |
| `foot_flat_front5_threshold` | 500 | 足平：前 5 行压力和 > 阈值 |
| `foot_flat_rear5_threshold` | 500 | 足平：后 5 行压力和 > 阈值（两者同时满足） |
| `foot_flat_fill_gap_s` | 0.04 | 足平段中 ≤ 该时长的断口补齐 |
| `foot_flat_min_duration_s` | 0.08 | 短于该时长的足平段丢弃 |
| `asz_lowpass_cutoff_hz` | 18 | asZ 积分前 2 阶 Butterworth 零相位低通截止频率 |
| `cycle_resample_points` | 101 | 每周期重采样点数（0–100 %） |
| `min_cycle_duration_s` | 0.4 | 短于该时长的周期不参与统计 |
| `mtc_min_peak_height_cm` | 1.0 | MTC 两侧波峰的最小高度 |
| `mtc_peak_prominence_cm` | null | 波峰最小突出度（null = 不限制） |
| `mtc_min_zero_grf_fraction` | 1.0 | 重采样后某相位的"摆动相占比"≥ 该值才允许作为 MTC 点 |
| `cop_lowpass_cutoff_hz` / `cop_lowpass_order` | 6 / 4 | COP-Y 低通（仅用于绘图） |

## 7. 两种 MTC 口径（重要）

| 口径 | 计算 | 本数据结果 |
|---|---|---|
| **平均曲线（PPT 口径）** | 先把所有周期平均成一条曲线，在平均曲线上找 MTC；± 为各周期在该相位的标准差 | **11.0 ± 10.2 mm @ 46 %** |
| 逐周期 | 每个周期各自找 MTC，再求均值 ± 标准差 | 5.2 ± 7.5 mm（33/34 周期有效） |

两者不同是正常的：各步 MTC 出现的相位不完全一样，平均后谷底被"抹平"抬高。**PPT 报的是平均曲线口径**；做逐步分析（例如每步的绊倒风险）时用逐周期口径，即 `*_cycles_mtc.csv` 里的 `mtc_mm`。

## 8. 局限与待办

- 结果尚 **未与动捕金标准对比**，目前只能作为趋势/对比参考。
- 漂移参考：周期末端（下一次足平前）|z| 均值 12.6 mm，与 MTC 本身量级相当。算法 **不** 强行把末端 z 拉回 0（那样会把误差藏起来），所以该值可以直接用来衡量这一次数据的可信度。
- 需要每步都有足平阶段；跑步、前脚掌着地、拖步等情况不适用。
- IMU 在鞋尖上表面，测的是 **该点** 的竖直位移，不是鞋尖最低点；脚尖背屈/跖屈引起的几何差异未做补偿。
- 只支持右脚单侧。

## 参考

- Fan B. et al. *Accurate foot clearance estimation during level and uneven ground walking using inertial sensors*. Meas. Sci. Technol. 31 (2020) 055106. 本方法从复现这篇文章出发，再根据我们的硬件（导航系加速度 + 压力鞋垫）做了改进，区别见 [docs/method.md](docs/method.md)。
