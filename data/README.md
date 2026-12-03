# data/

采集得到的 CSV 放这里（`scripts/record_trial.py` 默认保存到本目录）。新采集的数据默认被 `.gitignore` 忽略，不会误提交。

文件名：`年月日-时分_后缀.csv`。仓库自带一份示例 `260815-2238_walk-foot-flat.csv`，即 2026-08-20 组会 PPT 所用数据，可直接复现 PPT 结果。

## 列说明

每一行对应 **一个 IMU 蓝牙包**（200 Hz），鞋垫列取该时刻鞋垫的最新一帧。

| 列 | 含义 | MTC 算法是否使用 |
|---|---|---|
| `time_rel_s` | 电脑端相对录制开始的时间 (s) | 否 |
| `imu_timestamp_ms` | IMU 自带时间戳 (ms)，**算法时间轴以它为准** | ✅ |
| `imu_ctl_hex`, `imu_packet_len` | IMU 包的订阅位掩码与长度（排查丢字段用） | 否 |
| `right_cop_y` | 右鞋垫 COP-Y（行坐标，0 = 脚跟，15 = 脚尖） | 仅绘图 |
| `right_grf` | 右鞋垫全部传感点原始值之和（无单位） | ✅ 摆动相判定 GRF < 500 |
| `right_front5_sum` / `right_rear5_sum` | 鞋垫最前 5 行 / 最后 5 行之和 | ✅ 足平判定 |
| `right_row01_sum` … `right_row16_sum` | 每一行之和，row01 最靠脚尖 | 缺前/后 5 行列时用它补算 |
| `aX/aY/aZ(m/s^2)` | 机体系无重力加速度 | 否 |
| `Ax/Ay/Az(m/s^2)` | 机体系含重力加速度 | 否 |
| `Gx/Gy/Gz(deg/s)` | 角速度 | 否 |
| `angleX/Y/Z(deg)` | 欧拉角 | 否 |
| `asX/asY/asZ(m/s^2)` | **导航系（世界系）无重力加速度**，`asZ` 竖直向上为正 | ✅ 双积分得脚趾高度 |

自己用别的设备采集时，只要整理出 `imu_timestamp_ms`、`right_grf`、`right_cop_y`、`asZ(m/s^2)` 和 前/后 5 行压力和（或 16 行压力和）即可直接用本仓库分析。
