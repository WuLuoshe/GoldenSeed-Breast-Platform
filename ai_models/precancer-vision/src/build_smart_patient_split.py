"""SMART-OM 患者级划分 + 合并索引（只用训练部分，测试部分留出）。

为什么要患者级：同一位患者会拍 8 个解剖部位，如果同一人的图分到训练和测试，
模型等于"见过这个人"，指标会虚高。

产出：
    datasets/smart_split/test_manifest.json   —— 留出的患者（用于"手机影像"测试）
    datasets/merged2/index.json               —— 自有数据 + SMART 训练部分的合并索引

用法：
    python src/build_smart_patient_split.py --test-frac 0.2 --seed 42
"""
from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OPMD_IDX = ROOT / "datasets" / "opmd" / "index.json"
OPMD_IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
SMART = ROOT / "datasets" / "smart_om" / "raw" / "SMART-OM"
DESC = SMART / "Descriptors" / "03. Descriptors_for_lesion_annotation.xlsx"
OUT_MERGED = ROOT / "datasets" / "merged2" / "index.json"
OUT_TEST = ROOT / "datasets" / "smart_split" / "test_manifest.json"

EX = {".jpg", ".jpeg", ".png"}
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}
OPMD_MAP = {"homogenous leukoplakia": 2, "oral submucous fibrosis": 4}


def norm_stem(s: str) -> str:
    return re.sub(r"\.(jpg|jpeg|png)$", "", str(s).strip(), flags=re.I).upper().replace(" ", "")


def patient_of(stem: str) -> str | None:
    m = re.search(r"SMITA0*(\d+)", stem, re.I)
    return f"SMITA{int(m.group(1)):05d}" if m else None


def load_labels() -> dict[str, int]:
    mp = {}
    xl = pd.ExcelFile(DESC)
    df = pd.read_excel(xl, sheet_name="OPMD")
    for _, row in df.iterrows():
        name = str(row[df.columns[2]]).strip().lower()
        if name in OPMD_MAP:
            mp[norm_stem(row[df.columns[1]])] = OPMD_MAP[name]
    df = pd.read_excel(xl, sheet_name="Oral cancer")
    for fn in df[df.columns[1]]:
        mp[norm_stem(fn)] = 5
    return mp


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-frac", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    labels = load_labels()

    # ---- 收集 SMART 条目 ----
    entries = []          # (path, label, patient, cls_dir)
    for cls_dir, fixed in [("01. Normal", 1), ("03. OPMD", None), ("04. Oral Cancer", 5)]:
        base = SMART / cls_dir / "01. Unannotated"
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if not (p.is_file() and p.suffix.lower() in EX):
                continue
            stem = norm_stem(p.stem)
            cls = fixed if fixed else labels.get(stem)
            if cls is None:
                continue
            pid = patient_of(stem) or f"single:{stem}"     # 无 ID 的癌图各自成组
            entries.append({"path": str(p.relative_to(SMART)).replace("\\", "/"),
                            "label": cls, "patient": pid, "class_dir": cls_dir})

    # 患者是否跨类别
    p2c = defaultdict(set)
    for e in entries:
        p2c[e["patient"]].add(e["label"])
    multi = {k: v for k, v in p2c.items() if len(v) > 1}
    print(f"SMART 条目 {len(entries)} 张，涉及 {len(p2c)} 个患者组")
    print(f"跨类别的患者组：{len(multi)} 个" + (f"，例如 {list(multi.items())[:3]}" if multi else ""))

    # ---- 按患者全局划分（同一患者的所有图只进一侧）----
    # 患者会跨类别（61 个），所以必须全局分，不能按类分
    p2items = defaultdict(list)
    for e in entries:
        p2items[e["patient"]].append(e)

    # 用该患者的主导类别做分层，保证测试集有各类
    p2dom = {pid: Counter(e["label"] for e in its).most_common(1)[0][0]
             for pid, its in p2items.items()}

    train, test = [], []
    by_dom = defaultdict(list)
    for pid, dom in p2dom.items():
        by_dom[dom].append(pid)
    for dom, pids in by_dom.items():
        pids = sorted(pids)
        rng.shuffle(pids)
        n_test = max(1, int(round(len(pids) * args.test_frac)))
        test_pids = set(pids[:n_test])
        for pid in pids:
            (test if pid in test_pids else train).extend(p2items[pid])

    ct, cv = Counter(e["label"] for e in train), Counter(e["label"] for e in test)
    print(f"\n{'类别':<8}{'训练':>8}{'测试':>8}")
    for c in [1, 2, 4, 5]:
        print(f"{NAMES[c]:<8}{ct[c]:>8}{cv[c]:>8}")
    print(f"{'合计':<8}{len(train):>8}{len(test):>8}")
    tp = {e["patient"] for e in train}
    vp = {e["patient"] for e in test}
    assert not (tp & vp), "训练/测试患者有重叠！"
    print(f"患者：训练 {len(tp)} 个 / 测试 {len(vp)} 个（无重叠 ✅）")

    # ---- 合并索引：自有数据 + SMART 训练部分 ----
    idx = json.loads(OPMD_IDX.read_text(encoding="utf-8"))
    items = [{"root": "opmd", "path": it["path"], "label": it["label"], "patient": None}
             for it in idx["items"]]
    splits = {k: list(v) for k, v in idx["splits"].items()}
    start = len(items)
    for e in train:
        items.append({"root": "smart", "path": e["path"], "label": e["label"],
                      "patient": e["patient"]})
    splits["train"].extend(range(start, len(items)))

    OUT_MERGED.parent.mkdir(parents=True, exist_ok=True)
    OUT_MERGED.write_text(json.dumps({
        "roots": {"opmd": str(OPMD_IMG), "smart": str(SMART)},
        "classes": NAMES, "items": items, "splits": splits,
    }, ensure_ascii=False), encoding="utf-8")

    OUT_TEST.parent.mkdir(parents=True, exist_ok=True)
    OUT_TEST.write_text(json.dumps({
        "smart_root": str(SMART),
        "classes": NAMES,
        "items": [{"path": e["path"], "label": e["label"], "patient": e["patient"]}
                  for e in test],
        "note": "患者级留出，未参与任何训练",
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"\n合并索引：{OUT_MERGED.relative_to(ROOT)}（训练集 {len(splits['train'])}）")
    print(f"手机测试集：{OUT_TEST.relative_to(ROOT)}（{len(test)} 张）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
