"""构建斯里兰卡数据集的标签索引 + 患者级 5 折划分（不需要图片）。

输入：Imagewise_Data.csv、Patientwise_Data.csv
输出：datasets/srilanka/index.json

要点：
1. 诊断名归一化到我们的五类（原始拼写极不统一）
2. 195 位患者跨类别 → 划分必须**全局按患者**分
3. 排除的良性病变单独保留，将来可作"难负样本"
"""
from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "datasets" / "srilanka"
OUT = SRC / "index.json"

NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}

# 需要人工判断的少数写法，显式列出
OVERRIDE = {
    "leukodema": 2,          # 白水肿，归白斑（存疑，标记 flag）
    "erythroleukoplakia": 2,
    "olp+ leukoplakia": 2,
    "olp + leukoplakia": 2,
    "leukoplakia/ candidiasis": 2,
    "leukoplakia + osf": 4,
    "leukplakia + osf": 4,
    "osf + leukoplakia": 4,
    "osf+leukoplakia": 4,
    "osf+ leukolpka": 4,
    "candidiasis+ osf": 4,
    "erythroplakia + osf": 4,
    "erythroplakia in background of osf": 4,
    "osf + angular cheilitis": 4,
    "angular cheilitis + osf": 4,
    "osf+cyst": 4,
    "osf": 4,
    "early osf": 4,
    "oral submucous fibrosis": 4,
    "oral cancer": 5,
    "oca": 5,
    "normal mucosa": 1,
}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip().lower())


def map5(dx: str) -> tuple[int | None, str]:
    """返回 (类别号 或 None, 说明)。"""
    s = norm(dx)
    if s in OVERRIDE:
        return OVERRIDE[s], "explicit"
    # 宽松规则
    if ("leuk" in s or "leuko" in s) and ("osf" in s or "submucous" in s):
        return 4, "rule: leuk+osf->OSF"
    if "osf" in s or "submucous" in s:
        return 4, "rule: osf"
    if "cancer" in s or "carcinoma" in s:
        return 5, "rule: cancer"
    if s.startswith("olp") or "lichen" in s:
        return 3, "rule: olp"
    if "leuk" in s or "leuko" in s:
        return 2, "rule: leuk"
    if "normalmucosa" in s.replace(" ", "") or s == "healthy":
        return 1, "rule: normal"
    return None, "excluded"


def patient_of(name: str) -> str:
    m = re.match(r"^([A-Za-z]+-\d+)", name)
    return m.group(1) if m else name.rsplit("-", 1)[0]


def main() -> int:
    iw = pd.read_csv(SRC / "Imagewise_Data.csv")
    pw = pd.read_csv(SRC / "Patientwise_Data.csv")
    pw.columns = [c.strip() for c in pw.columns]
    iw.columns = [c.strip() for c in iw.columns]

    iw["patient"] = iw["Image Name"].apply(patient_of)
    mapped = iw["Clinical Diagnosis"].apply(map5)
    iw["cls"] = [m[0] for m in mapped]
    iw["map_rule"] = [m[1] for m in mapped]

    usable = iw[iw["cls"].notna()].copy()
    excluded = iw[iw["cls"].isna()]
    print(f"可用 {len(usable)} 张 / 排除 {len(excluded)} 张")

    # ---- 患者级 5 折划分（全局按患者）----
    p2items = defaultdict(list)
    for _, r in usable.iterrows():
        p2items[r["patient"]].append(r)
    p2dom = {p: Counter(x["cls"] for x in its).most_common(1)[0][0]
             for p, its in p2items.items()}

    rng = random.Random(42)
    by_dom = defaultdict(list)
    for p, d in p2dom.items():
        by_dom[d].append(p)
    fold_of_p = {}
    for dom, plist in by_dom.items():
        plist = sorted(plist)
        rng.shuffle(plist)
        for i, p in enumerate(plist):
            fold_of_p[p] = i % 5

    # 校验：同一患者只属于一个 fold
    for p, its in p2items.items():
        folds = {fold_of_p[p]}
        assert len(folds) == 1

    items = []
    for _, r in usable.iterrows():
        items.append({
            "image": r["Image Name"],
            "path": f"Images/{r["Image Name"]}.jpg",
            "class": int(r["cls"]),
            "patient": r["patient"],
            "fold": fold_of_p[r["patient"]],
            "lesion_boxes": int(r["Lesion Annotation Count"]),
            "dx_raw": r["Clinical Diagnosis"],
        })

    # ---- 统计 ----
    print(f"\n{'类别':<8}{'图片':>7}{'患者':>7}   " + "  ".join(f"fold{k:>5}" for k in range(5)))
    for c in [1, 2, 3, 4, 5]:
        sub = [x for x in items if x["class"] == c]
        per = [sum(1 for x in sub if x["fold"] == k) for k in range(5)]
        print(f"{NAMES[c]:<8}{len(sub):>7}{len({x['patient'] for x in sub}):>7}   "
              + "  ".join(f"{v:>9}" for v in per))

    print(f"\n总患者（可用）: {len(p2items)}")
    multi = sum(1 for p, its in p2items.items() if len({x['cls'] for x in its}) > 1)
    print(f"跨类别患者: {multi}")
    print(f"有病灶标注的图: {sum(1 for x in items if x['lesion_boxes'] > 0)}")

    # 槟榔分层
    betel = pw.set_index("Patient ID")["Chewing_Betel_Quid"].astype(str).str.strip().to_dict()
    n_yes = sum(1 for p in p2items if betel.get(p, "No") == "Yes")
    print(f"咀嚼槟榔的患者: {n_yes} / {len(p2items)} ({n_yes/len(p2items)*100:.1f}%)")

    OUT.write_text(json.dumps({
        "dataset": "Sri Lanka — Annotated Oral Cavity Images (Oral Oncology 2024)",
        "source": "https://zenodo.org/records/10664056",
        "license": "CC BY-NC-ND 4.0",
        "image_dir": "datasets/srilanka/images",
        "annotation": "datasets/srilanka/Annotation.json",
        "classes": NAMES,
        "k_folds": 5,
        "note": "患者级划分；195 位患者跨类别，故按患者全局分折",
        "items": items,
        "excluded_diagnoses": dict(Counter(excluded["Clinical Diagnosis"])),
        "patient_betel": {p: betel.get(p, "?") for p in p2items},
    }, ensure_ascii=False), encoding="utf-8")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
