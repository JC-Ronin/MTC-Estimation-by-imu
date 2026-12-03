"""基于单个足部 IMU + 足底压力鞋垫的最小脚趾离地间隙（MTC）估计。

对应 2026-08-20 大组会 PPT 中使用的方法（原脚本版本号 03-05）：
足平（foot flat）区间硬约束 v_z=0、z=0，足平结束后对导航系竖直加速度 asZ 做双积分。
"""

from .config import MTCConfig
from .pipeline import TrialResult, estimate_mtc, save_outputs

__all__ = ["MTCConfig", "TrialResult", "estimate_mtc", "save_outputs"]
__version__ = "1.0.0"
