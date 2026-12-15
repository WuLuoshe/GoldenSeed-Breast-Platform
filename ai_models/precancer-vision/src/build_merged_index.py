"""构建合并数据集索引：自有 1,348 张 + SMART-OM 子集。

映射规则（只取 SMART-OM 的 "01. Unannotated"，其余标注目录是同一批图的副本）：
    Normal                        → Normal (1)
    OPMD / Homogenous Leukoplakia → OLK    (2)
    OPMD / Oral submucous fibrosis→ OSF    (4)
    Oral Cancer (Neoplasm/ulcer)  → OCA    (5)
    Variation from normal         → 排除（不在我们五分类体系内）
    OPMD 其它（Tobacco pouch keratosis / Smoker's palate / Erythroplakia）→ 排除

划分：
    自有数据保持原有的 train/val/test 不变（test 204 张始终不参与训练）
    SMART-OM 全部进 train（带患者 ID，同一患者的图不会跨集）

产出：datasets/merged/index.json
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OPMD_IDX = ROOT / "datasets" / "opmd" / "index.json"
OPMD_IMG = ROOT / "datasets" / "opmd" / "raw" / "mouth_data"
SMART = ROOT / "datasets" / "smart_om" / "raw" / "SMART-OM"
DESC = SMART / "Descriptors" / "03. Descriptors_for_lesion_annotation.xlsx"
OUT = ROOT / "datasets" / "merged" / "index.json"

EX = {".jpg", ".jpeg", ".png"}
NAMES = {1: "Normal", 2: "OLK", 3: "OLP", 4: "OSF", 5: "OCA"}

# OPMD 病灶名 → 我们的类别
OPMD_MAP = {
    "homogenous leukoplakia": 2,
    "oral submucous fibrosis": 4,
    # 以下排除
    "tobacco pouch keratosis": None,
    "smoker's palate": None,
    "erythroplakia": None,
    "erythro-leukoplakia": None,
}


def norm_stem(s: str) -> str:
    return re.sub(r"\.(jpg|jpeg|png)$", "", str(s).strip(), flags=re.I).upper().replace(" ", "")


def patient_of(stem: str) -> str | None:
    m = re.search(r"SMITA0*(\d+)", stem, re.I)
    return f"SMITA{int(m.group(1)):05d}" if m else None


def load_smart_labels() -> dict[str, int]:
    """从病灶描述符表读出 文件名 → 我们的类别。"""
    mp: dict[str, int] = {}
    xl = pd.ExcelFile(DESC)
    # OPMD
    df = pd.read_excel(xl, sheet_name="OPMD")
    fcol, lcol = df.columns[1], df.columns[2]
    for _, row in df.iterrows():
        name = str(row[lcol]).strip().lower()
        cls = OPMD_MAP.get(name, "missing")
        if cls == "missing":
            continue
        if cls is None:
            continue
        mp[norm_stem(row[fcol])] = cls
    # Oral cancer
    df = pd.read_excel(xl, sheet_name="Oral cancer")
    fcol = df.columns[1]
    for fn in df[fcol]:
        mp[norm_stem(fn)] = 5
    return mp


def main() -> int:
    smart_labels = load_smart_labels()
    print(f"描述符里解析到 {len(smart_labels)} 条病灶标签")

    # ---- 自有数据 ----
    idx = json.loads(OPMD_IDX.read_text(encoding="utf-8"))
    items = []
    for it in idx["items"]:
        items.append({"root": "opmd", "path": it["path"], "label": it["label"],
                      "patient": None})
    splits = {k: list(v) for k, v in idx["splits"].items()}
    n_ours = len(items)
    print(f"自有数据 {n_ours} 张（train {len(splits['train'])} / val {len(splits['val'])} / test {len(splits['test'])}）")

    # ---- SMART-OM ----
    added, skipped = [], Counter()
    unannot = [d for d in SMART.iterdir() if d.is_dir() and d.name[:2].isdigit()]
    for cls_dir in sorted(unannot):
        base = cls_dir / "01. Unannotated"
        if not base.exists():
            continue
        for p in sorted(base.rglob("*")):
            if not (p.is_file() and p.suffix.lower() in EX):
                continue
            stem = norm_stem(p.stem)
            if cls_dir.name.startswith("01."):          # Normal
                cls = 1
            elif cls_dir.name.startswith("02."):        # Variation → 排除
                skipped["variation"] += 1
                continue
            else:
                cls = smart_labels.get(stem)
                if cls is None:
                    skipped[f"unmapped:{cls_dir.name[:12]}"] += 1
                    continue
            pid = patient_of(stem) or f"single:{stem}"
            added.append({"root": "smart", "path": str(p.relative_to(SMART)).replace("\\", "/"),
                          "label": cls, "patient": pid})

    start = len(items)
    items.extend(added)
    splits["train"].extend(range(start, len(items)))

    # ---- 统计 ----
    print(f"\nSMART-OM 并入 {len(added)} 张，排除 {dict(skipped)}")
    cnt_all = Counter(it["label"] for it in items)
    cnt_tr = Counter(items[i]["label"] for i in splits["train"])
    print(f"\n{'类别':<8}{'合计':>8}{'训练':>8}")
    for c in [1, 2, 3, 4, 5]:
        print(f"{NAMES[c]:<8}{cnt_all[c]:>8}{cnt_tr[c]:>8}")
    print(f"{'总计':<8}{len(items):>8}{len(splits['train']):>8}")

    # 患者数
    pids = {it["patient"] for it in items if it["patient"] and it["root"] == "smart"}
    print(f"\nSMART 侧唯一患者（训练集内）: {len(pids)}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "roots": {"opmd": str(OPMD_IMG), "smart": str(SMART)},
        "classes": NAMES,
        "items": items,
        "splits": splits,
    }, ensure_ascii=False), encoding="utf-8")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
