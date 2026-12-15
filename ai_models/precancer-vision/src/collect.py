"""汇总：把所有 runs/ 下的 metrics.json 拼成一张对照表。

用法（在 GoldenSeed-AI-Lab 目录下）：
    .venv-01\\Scripts\\python.exe src\\collect.py
    .venv-01\\Scripts\\python.exe src\\collect.py --out results/骨干对照表.md
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent


def load_all(runs_dir: Path) -> list[dict]:
    rows = []
    for mf in runs_dir.rglob("metrics.json"):
        rel = str(mf.parent.relative_to(ROOT))
        if "smoke" in rel.lower():        # 跳过冒烟测试
            continue
        if "test_eval" in rel.lower():    # 留出测试单独报，不混进骨干表
            continue
        try:
            m = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        m["_path"] = rel
        m["_mtime"] = mf.stat().st_mtime
        rows.append(m)

    # 同一个 (模型×模式×尺寸×权重×种子) 只保留最新一次，避免重复计数
    # 老实验的 metrics 里没有 bg_aug 字段，从路径推断
    for r in rows:
        if "bg_aug" not in r:
            r["bg_aug"] = "bgaug" in r["_path"].lower()

    latest: dict[tuple, dict] = {}
    for r in rows:
        k = (r.get("model"), r.get("mode"), r.get("size"),
             r.get("oc_boost", 1.0), r.get("bg_aug"), r.get("seed"), r.get("unfreeze"))
        if k not in latest or r["_mtime"] > latest[k]["_mtime"]:
            latest[k] = r
    return list(latest.values())


def agg(rows: list[dict], key: str) -> str:
    vals = [r[key] for r in rows if isinstance(r.get(key), (int, float)) and not np.isnan(r[key])]
    if not vals:
        return "—"
    if len(vals) == 1:
        return f"{vals[0]:.4f}"
    return f"{np.mean(vals):.4f} ± {np.std(vals):.4f}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="runs")
    ap.add_argument("--out", default="results/骨干对照表.md")
    args = ap.parse_args()

    runs_dir = ROOT / args.runs
    if not runs_dir.exists():
        print(f"[X] 找不到 {runs_dir}")
        return 1

    rows = load_all(runs_dir)
    if not rows:
        print("[X] 没找到任何 metrics.json")
        return 1

    # 按 (model, mode, size, oc_boost) 分组
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        groups[(r.get("model", "?"), r.get("mode", "?"),
                r.get("size", "?"), r.get("oc_boost", 1.0),
                "bg-aug" if r.get("bg_aug") else "base")].append(r)

    order = {"linear": 0, "zero_shot": 1, "partial1": 2, "partial2": 3, "partial3": 4}

    def sort_key(k):
        name, mode, size, ocb, aug = k
        return (name, order.get(mode, 9), mode, str(size), ocb, aug)

    lines = []
    lines.append("# 分类骨干对照表（自动生成）\n")
    lines.append(f"共 {len(rows)} 次实验（已排除冒烟测试），{len(groups)} 个（模型 × 模式 × 尺寸）组合。\n")
    lines.append("| 模型 | 模式 | 尺寸 | OCA权重 | 增强 | 五分类 F1 | acc | 高风险 AUROC | 灵敏度 | 特异度 | 癌→癌前 | 训练(min) | 显存(GB) |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")

    for k in sorted(groups, key=sort_key):
        rs = groups[k]
        oca = [r.get("oca_as_precancer") for r in rs if r.get("oca_as_precancer") is not None]
        oca_s = f"{int(np.mean(oca))}" if oca else "—"
        tm = [r.get("train_minutes") for r in rs if r.get("train_minutes")]
        vram = [r.get("peak_vram_gb") for r in rs if r.get("peak_vram_gb")]
        tm_s = f"{np.mean(tm):.1f}" if tm else "—"
        vr_s = f"{np.mean(vram):.1f}" if vram else "—"
        lines.append(
            f"| {k[0]} | {k[1]} | {k[2]} | {k[3]} | {k[4]} | {agg(rs,'macro_f1_5')} | {agg(rs,'acc5')} | "
            f"{agg(rs,'risk_auroc')} | {agg(rs,'risk_sens')} | {agg(rs,'risk_spec')} | "
            f"{oca_s} | {tm_s} | {vr_s} |"
        )

    # 逐类召回（只看有 3 种子的组合，取均值）
    lines.append("\n## 逐类召回（均值）\n")
    lines.append("| 模型 | 模式 | 尺寸 | Normal | OLK | OLP | OSF | OCA |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for k in sorted(groups, key=sort_key):
        rs = [r for r in groups[k] if "per_class_recall" in r]
        if not rs:
            continue
        cells = []
        for c in ("Normal", "OLK", "OLP", "OSF", "OCA"):
            v = [r["per_class_recall"].get(c) for r in rs if r["per_class_recall"].get(c) is not None]
            cells.append(f"{np.mean(v):.2f}" if v else "—")
        lines.append(f"| {k[0]} | {k[1]} | {k[2]} | " + " | ".join(cells) + " |")

    lines.append("\n## 明细\n")
    lines.append("| 文件 | F1 | AUROC | seed |")
    lines.append("|---|---|---|---|")
    for r in sorted(rows, key=lambda x: x["_path"]):
        f1 = r.get("macro_f1_5", float("nan"))
        au = r.get("risk_auroc", float("nan"))
        lines.append(f"| {r['_path']} | {f1:.4f} | {au:.4f} | {r.get('seed','—')} |")

    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines[:40]))
    print(f"\n完整表已保存：{out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
