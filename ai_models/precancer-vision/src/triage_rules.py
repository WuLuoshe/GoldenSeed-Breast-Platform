"""筛查路径规则引擎（纯逻辑，不依赖任何模型）。

三个判断层：
    1. 红旗症状 → 直接转诊，不进入 AI 环节
    2. 高危因素问卷 → 分层（决定要不要查、多久查一次）
    3. 八部位完整性 → 判断采集是否合格

设计依据：口腔癌筛查中，红旗症状（2 周不愈溃疡、可触及肿块、张口受限等）
的阳性预测值远高于任何图像模型，因此必须排在最前面。
"""
from __future__ import annotations

from typing import Literal

# ---------------- 红旗症状 ----------------
RED_FLAGS: dict[str, str] = {
    "ulcer_2w": "口腔溃疡超过 2 周不愈",
    "bleeding": "口腔反复出血或不明原因疼痛",
    "mass": "可触及的肿块或硬结",
    "trismus": "张口受限（张口度 < 3 指）",
    "dysphagia": "吞咽困难或说话改变",
    "lymph": "颈部淋巴结肿大（无痛、质硬）",
}

SITES: list[tuple[str, str]] = [
    ("buccal_r", "右侧颊黏膜"),
    ("buccal_l", "左侧颊黏膜"),
    ("tongue_dorsal", "舌背"),
    ("tongue_ventral", "舌腹 / 口底"),
    ("palate_hard", "硬腭"),
    ("palate_soft", "软腭 / 咽前柱"),
    ("gingiva", "上下牙龈"),
    ("lip", "唇 / 口角"),
]

PATHWAY = Literal["red_flag", "ai_screen", "routine"]


def check_red_flags(flags: dict[str, bool]) -> dict:
    """红旗症状筛查。任一项为真 → 直接转诊。"""
    hit = [RED_FLAGS[k] for k, v in flags.items() if v and k in RED_FLAGS]
    if hit:
        return {
            "pathway": "red_flag",
            "triggered": hit,
            "action": "跳过 AI 判定，直接转诊至口腔科/头颈外科",
            "reason": "红旗症状的阳性预测值高于图像模型，不应等待 AL 结果",
            "skip_ai": True,
        }
    return {"pathway": None, "triggered": [], "skip_ai": False}


def risk_tier(age: int, betel: bool, betel_years: int, betel_per_day: int,
              smoke: bool, alcohol: bool, prior_opmd: bool,
              family_history: bool) -> dict:
    """高危因素分层。返回 低/中/高 三档与建议复查间隔。"""
    score = 0
    factors: list[tuple[str, int]] = []

    if age >= 60:
        score += 2; factors.append(("年龄 ≥60 岁", 2))
    elif age >= 40:
        score += 1; factors.append(("年龄 40–59 岁", 1))

    if betel:
        # 槟榔按暴露剂量加权：年限 × 每日包数
        dose = max(1, betel_years) * max(1, betel_per_day)
        if dose >= 100:
            score += 5; factors.append((f"槟榔暴露高（{betel_years} 年 × {betel_per_day} 次/日）", 5))
        elif dose >= 40:
            score += 4; factors.append((f"槟榔暴露中（{betel_years} 年 × {betel_per_day} 次/日）", 4))
        else:
            score += 3; factors.append((f"咀嚼槟榔（{betel_years} 年 × {betel_per_day} 次/日）", 3))

    if smoke:
        score += 2; factors.append(("吸烟", 2))
    if alcohol:
        score += 1; factors.append(("饮酒", 1))
    if prior_opmd:
        score += 4; factors.append(("既往癌前病变史", 4))
    if family_history:
        score += 3; factors.append(("口腔癌家族史", 3))

    if score >= 6:
        tier, interval = "高", "立即检查，之后 3 个月复查"
    elif score >= 3:
        tier, interval = "中", "6 个月内检查，之后每年复查"
    else:
        tier, interval = "低", "每年常规复查"

    factors.sort(key=lambda x: -x[1])
    return {"score": score, "tier": tier, "interval": interval,
            "top_factors": [{"name": n, "points": p} for n, p in factors[:4]]}


def check_sites(captured: list[str]) -> dict:
    """八部位完整性校验。"""
    have = {s for s in captured if s in dict(SITES)}
    missing = [(k, n) for k, n in SITES if k not in have]
    return {
        "required": len(SITES),
        "captured": len(have),
        "missing": [{"key": k, "name": n} for k, n in missing],
        "complete": len(missing) == 0,
        "hint": ("部位已齐全" if not missing
                 else f"还缺 {len(missing)} 个部位：" + "、".join(n for _, n in missing)),
    }


def triage(red_flags: dict[str, bool], age: int, betel: bool = False,
           betel_years: int = 0, betel_per_day: int = 0, smoke: bool = False,
           alcohol: bool = False, prior_opmd: bool = False,
           family_history: bool = False, captured_sites: list[str] | None = None) -> dict:
    """完整筛查路径判定。"""
    rf = check_red_flags(red_flags)
    if rf["skip_ai"]:
        return {"pathway": "red_flag", "red_flag": rf,
                "risk": None, "sites": check_sites(captured_sites or []),
                "next": "直接转诊，无需拍照与 AI 判定"}

    risk = risk_tier(age, betel, betel_years, betel_per_day, smoke,
                     alcohol, prior_opmd, family_history)
    sites = check_sites(captured_sites or [])

    if risk["tier"] == "低":
        pathway, nxt = "routine", "每年复查 + 健康教育，可按需做一次 AI 筛查"
    else:
        pathway = "ai_screen"
        nxt = ("进入 AI 判定" + ("" if sites["complete"] else "，并补齐缺失部位照片"))

    return {"pathway": pathway, "red_flag": rf, "risk": risk,
            "sites": sites, "next": nxt}


if __name__ == "__main__":
    import json
    demo = triage(
        red_flags={"ulcer_2w": False, "mass": False},
        age=55, betel=True, betel_years=12, betel_per_day=10,
        smoke=True, prior_opmd=False, family_history=False,
        captured_sites=["buccal_r", "buccal_l", "tongue_dorsal"],
    )
    print(json.dumps(demo, ensure_ascii=False, indent=2))
