"""
表格模型工厂。

内置（sklearn，无额外依赖）：
    lr   逻辑回归（可解释，基线首选）
    hgb  HistGradientBoosting（GBDT 内置实现）

预留第三方 GBDT（缺库时不崩，显式提示）：
    lightgbm / xgboost / catboost
"""
from __future__ import annotations

from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression


def get_model(name: str, seed: int = 0):
    name = name.lower()
    if name == "lr":
        return LogisticRegression(max_iter=1000, class_weight="balanced")
    if name == "hgb":
        return HistGradientBoostingClassifier(class_weight="balanced", random_state=seed)
    if name == "lightgbm":
        try:
            from lightgbm import LGBMClassifier
            return LGBMClassifier(class_weight="balanced", random_state=seed)
        except ImportError as e:
            raise RuntimeError("lightgbm 未安装，请先 pip install lightgbm") from e
    if name == "xgboost":
        try:
            from xgboost import XGBClassifier
            return XGBClassifier(eval_metric="logloss", random_state=seed)
        except ImportError as e:
            raise RuntimeError("xgboost 未安装，请先 pip install xgboost") from e
    raise ValueError(f"未知模型: {name}")


AVAILABLE = ["lr", "hgb"]
