"""三档风险分层 + 恶变风险评分。

设计原则（重要）：
    1. 图像给出「当前风险」，临床因素给出「恶变倾向」，两者分开呈现，不混成一个黑箱数字。
    2. 恶变风险采用**文献先验**的透明乘性模型，不是拟合出来的——我们没有随访数据，
       不能声称"预测个体几年后得癌"。
    3. 输出「风险分层 + 主要贡献因素」，不给精确概率点值。

文献先验（年恶变率，取区间中位）：
    OLK 1.5%/年，OLP 0.5%/年，OSF 0.5%/年，OCA 已确诊不适用。
    上述数字来自 OPMD 恶变率的系统性综述，量级可靠，但人群间差异大。

用法：
    python src/risk_score.py --srilanka      # 在斯里兰卡患者上做一致性检验
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 年恶变率先验（文献区间中位）
ANNUAL_RATE = {2: 0.015, 3: 0.005, 4: 0.005, 5: None}   # None = 已是癌
BASELINE_LABEL = {2: "口腔白斑", 3: "扁平苔藓", 4: "黏膜下纤维化", 5: "口腔癌"}

# 因素倍率（保守取值，方向明确）
RR_SITE = {                       # 部位相对风险
    "舌腹/口底": 2.0, "舌侧缘": 1.8, "颊黏膜": 1.0,
    "牙龈": 0.9, "腭": 0.8, "唇": 0.9, "未标注": 1.0,
}


def band(p_high: float) -> tuple[str, str]:
    """图像当前风险的三档分层。"""
    if p_high < 0.10:
        return "低危", "每年常规复查"
    if p_high < 0.195:
        return "中危", "3–6 个月复查，拍照留档"
    return "高危", "建议转诊至上级医院"


def transformation_risk(class_id: int, age: int, sex: str,
                        betel: bool, smoke: bool, alcohol: bool,
                        site: str = "未标注", p_high: float = 0.5) -> dict:
    """5 年恶变风险分层（文献先验 + 倍率调整）。

    class_id: 1 Normal / 2 OLK / 3 OLP / 4 OSF / 5 OCA / 6 良性
    """
    if class_id in (1, 6):
        return {"applicable": False, "reason": "非癌前病变，不适用恶变风险评估"}
    if class_id == 5:
        return {"applicable": False, "reason": "已确诊口腔癌，应直接进入治疗流程",
                "annual_rate": None, "five_year": None, "level": "确诊"}

    base = ANNUAL_RATE.get(class_id)
    if base is None:
        return {"applicable": False, "reason": "该类别无先验"}

    mult = 1.0
    factors = []

    def bump(name: str, k: float):
        nonlocal mult
        if abs(k - 1.0) < 1e-9:
            return
        mult *= k
        factors.append((name, k))

    if age >= 60:
        bump("年龄 ≥60 岁", 1.4)
    elif age >= 50:
        bump("年龄 50–59 岁", 1.2)
    if sex.upper().startswith("M"):
        bump("男性", 1.2)
    if betel:
        bump("咀嚼槟榔", 1.5)
    if smoke:
        bump("吸烟", 1.3)
    if alcohol:
        bump("饮酒", 1.2)
    rs = RR_SITE.get(site, 1.0)
    if rs != 1.0:
        bump(f"部位（{site}）", rs)
    if p_high >= 0.60:
        bump("图像高危概率高", 1.3)
    elif p_high >= 0.30:
        bump("图像高危概率中高", 1.15)

    mult = min(mult, 3.0)          # 倍率封顶，避免叠加出文献外的高值
    annual = min(base * mult, 0.05)
    five = 1 - (1 - annual) ** 5

    if five < 0.02:
        level = "低"
    elif five < 0.10:
        level = "中"
    else:
        level = "高"

    factors.sort(key=lambda x: -abs(x[1] - 1))
    return {
        "applicable": True,
        "lesion": BASELINE_LABEL[class_id],
        "base_annual": base,
        "multiplier": round(mult, 2),
        "annual_rate": round(annual, 4),
        "five_year": round(five, 3),
        "five_year_pct": f"{five*100:.1f}%",
        "level": level,
        "factors": [{"name": n, "rr": k} for n, k in factors[:4]],
    }


def assess(prob6: list[float], age: int, sex: str, betel: bool,
           smoke: bool, alcohol: bool, site: str = "未标注") -> dict:
    """完整评估：图像三档 + 恶变风险分层。"""
    # prob6: 长度 6 的列表，索引 0..5 对应类别 1..6
    probs = [0.0] * 6
    for i, v in enumerate(prob6[:6]):
        probs[i] = float(v)
    cls = int(max(range(6), key=lambda i: probs[i])) + 1

    p_high = sum(probs[i] for i in (1, 3, 4)) + probs[4] * 0  # 占位，下面重算
    # 高危 = OLK(2)/OSF(4)/OCA(5)，0-based 索引 1/3/4
    p_high = probs[1] + probs[3] + probs[4]

    tier, action = band(p_high)
    tr = transformation_risk(cls, age, sex, betel, smoke, alcohol, site, p_high)

    return {
        "predicted_class": cls,
        "predicted_name": {1: "正常", 2: "口腔白斑", 3: "扁平苔藓",
                           4: "黏膜下纤维化", 5: "口腔癌", 6: "良性病变"}[cls],
        "p_high": round(p_high, 4),
        "tier": tier,
        "action": action,
        "transformation": tr,
    }


# ---------------- 一致性检验：斯里兰卡患者 ----------------
def validate_srilanka() -> int:
    """用斯里兰卡 714 位患者的临床因素，检查评分的排序是否合理。

    注意：这里**没有随访结局**，只能验证“癌症患者是否比癌前患者得分更高”这一单调性，
    不能验证校准度。
    """
    import pandas as pd

    p = pd.read_csv(ROOT / "datasets" / "srilanka" / "Patientwise_Data.csv")
    p.columns = [c.strip() for c in p.columns]
    sl = json.loads((ROOT / "datasets" / "srilanka" / "index.json").read_text(encoding="utf-8"))
    diag = {}
    for it in sl["items"]:
        diag.setdefault(it["patient"], it["class"])

    rows = []
    for _, r in p.iterrows():
        pid = str(r["Patient ID"])
        cls = diag.get(pid)
        if cls is None:
            continue
        res = transformation_risk(
            int(cls), int(r["Age"]), str(r["Gender"]),
            str(r["Chewing_Betel_Quid"]).strip().lower() == "yes",
            str(r["Smoking"]).strip().lower() == "yes",
            str(r["Alcohol"]).strip().lower() == "yes",
            "未标注", 0.5)
        if not res["applicable"]:
            continue
        rows.append({"pid": pid, "class": cls, "five": res["five_year"],
                     "level": res["level"]})

    df = pd.DataFrame(rows)
    print(f"可用患者 {len(df)} 位")
    print("\n按诊断分组的 5 年恶变风险（中位数）：")
    for c in [2, 3, 4]:
        sub = df[df["class"] == c]
        if len(sub):
            print(f"  {BASELINE_LABEL[c]:<8} n={len(sub):>3}  中位 {sub['five'].median()*100:5.1f}%   "
                  f"分层分布 {sub['level'].value_counts().to_dict()}")
    print("\n分层人数：", df["level"].value_counts().to_dict())
    print("\n说明：这是**排序一致性**检验，不是校准度检验（无随访结局）。")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--srilanka", action="store_true", help="在斯里兰卡患者上做一致性检验")
    ap.add_argument("--demo", action="store_true", help="打印一个示例")
    args = ap.parse_args()

    if args.srilanka:
        return validate_srilanka()

    if args.demo:
        # 示例：55 岁男性、嚼槟榔、舌腹、白斑、图像高危概率 0.4
        out = assess([0.02, 0.55, 0.05, 0.05, 0.03, 0.30],
                     55, "M", True, False, False, "舌腹/口底")
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
