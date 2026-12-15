"""一页筛查报告（PDF）。

内容：受检者信息 / 原图 / 风险档位 / 五分类概率 / 恶变风险分层 / 复查建议 / 免责声明
用法：被 api_extra.py 调用；也可单独测试 python src/report_pdf.py
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
FONT_CANDIDATES = [
    ("SimHei", "C:/Windows/Fonts/simhei.ttf"),
    ("MSYH", "C:/Windows/Fonts/msyh.ttc"),
]

FONT = None
for name, path in FONT_CANDIDATES:
    if Path(path).exists():
        try:
            pdfmetrics.registerFont(TTFont(name, path))
            FONT = name
            break
        except Exception:
            continue
if FONT is None:
    FONT = "Helvetica"          # 兜底（中文会乱码，但不至于崩）

W, H = A4                        # 595 x 842
M = 46                           # 页边距
NAVY = (0.12, 0.31, 0.47)
GRAY = (0.45, 0.45, 0.45)


def _text(c, x, y, s, size=10.5, color=(0, 0, 0), bold=False):
    c.setFont(FONT, size)
    c.setFillColorRGB(*color)
    c.drawString(x, y, str(s))
    c.setFillColorRGB(0, 0, 0)


def _rule(c, y, x0=M, x1=W - M, color=(0.8, 0.8, 0.8), width=0.6):
    c.setStrokeColorRGB(*color)
    c.setLineWidth(width)
    c.line(x0, y, x1, y)


def _box(c, x, y, w, h, fill=None, stroke=(0.85, 0.85, 0.85)):
    if fill:
        c.setFillColorRGB(*fill)
        c.rect(x, y, w, h, stroke=0, fill=1)
    c.setStrokeColorRGB(*stroke)
    c.setLineWidth(0.7)
    c.rect(x, y, w, h, stroke=1, fill=0)
    c.setFillColorRGB(0, 0, 0)


TIER_COLOR = {"低危": (0.18, 0.62, 0.36), "中危": (0.85, 0.55, 0.10),
              "高危": (0.80, 0.20, 0.20), "确诊": (0.55, 0.10, 0.10)}


def build_report(out_path: str | Path, data: dict, image_path: str | None = None) -> Path:
    out_path = Path(out_path)
    c = canvas.Canvas(str(out_path), pagesize=A4)

    # ---------- 页眉 ----------
    c.setFillColorRGB(*NAVY)
    c.rect(0, H - 62, W, 62, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    c.setFont(FONT, 17)
    c.drawString(M, H - 34, "口腔智护 · 癌前病变筛查报告")
    c.setFont(FONT, 9)
    c.drawString(M, H - 50, "Oral Potentially Malignant Disorders Screening Report")
    c.drawRightString(W - M, H - 34, data.get("report_id", ""))
    c.setFillColorRGB(0, 0, 0)

    y = H - 84

    # ---------- 受检者信息 ----------
    info = data.get("patient", {})
    pairs = [
        ("姓名 / 编号", info.get("name", "—")),
        ("年龄", f"{info.get('age', '—')} 岁"),
        ("性别", info.get("sex", "—")),
        ("筛查日期", info.get("date", datetime.now().strftime("%Y-%m-%d"))),
    ]
    x = M
    for i, (k, v) in enumerate(pairs):
        _text(c, x, y, k, 8.5, GRAY)
        _text(c, x, y - 14, v, 11)
        x += (W - 2 * M) / 4
    y -= 34
    _rule(c, y)

    # ---------- 风险档位 ----------
    y -= 28
    tier = data.get("tier", "—")
    col = TIER_COLOR.get(tier, (0.4, 0.4, 0.4))
    _text(c, M, y, "综合判定", 9, GRAY)
    c.setFillColorRGB(*col)
    c.setFont(FONT, 26)
    c.drawString(M, y - 26, tier)
    c.setFillColorRGB(0, 0, 0)
    _text(c, M + 90, y - 12, data.get("action", ""), 10.5)
    if data.get("p_high") is not None:
        _text(c, M + 90, y - 26, f"高危概率 {data['p_high']*100:.1f}%", 9, GRAY)

    # 原图
    if image_path and Path(image_path).exists():
        try:
            ir = ImageReader(str(image_path))
            iw, ih = ir.getSize()
            box = 128
            scale = min(box / iw, box / ih)
            dw, dh = iw * scale, ih * scale
            c.drawImage(ir, W - M - dw, y - 40, dw, dh, preserveAspectRatio=True, mask="auto")
            c.setStrokeColorRGB(0.8, 0.8, 0.8)
            c.rect(W - M - box, y - 40, box, box, stroke=1, fill=0)
        except Exception:
            pass

    y -= 52
    _rule(c, y)

    # ---------- 五分类概率 ----------
    y -= 26
    _text(c, M, y, "病变分型概率", 10, NAVY)
    probs = data.get("probabilities") or []
    names = data.get("class_names") or ["正常", "白斑", "苔藓", "纤维化", "癌"]
    if probs:
        by = y - 16
        bar_w = 250
        for i, p in enumerate(probs[:5]):
            yy = by - i * 17
            _text(c, M, yy, names[i], 9)
            c.setFillColorRGB(0.90, 0.90, 0.92)
            c.rect(M + 56, yy - 1, bar_w, 9, stroke=0, fill=1)
            c.setFillColorRGB(*NAVY)
            c.rect(M + 56, yy - 1, bar_w * float(p), 9, stroke=0, fill=1)
            c.setFillColorRGB(0, 0, 0)
            _text(c, M + 56 + bar_w + 8, yy, f"{float(p)*100:.1f}%", 8.5, GRAY)
        y = by - 5 * 17 - 6

    # ---------- 恶变风险 ----------
    tr = data.get("transformation") or {}
    if tr.get("applicable"):
        y -= 14
        _text(c, M, y, "5 年恶变风险分层", 10, NAVY)
        y -= 16
        _text(c, M, y, f"{tr.get('lesion','')}：基线年恶变率 {tr.get('base_annual',0)*100:.1f}%",
              9.5)
        y -= 14
        _text(c, M, y, f"综合倍率 ×{tr.get('multiplier',1)} → "
                       f"5 年风险约 {tr.get('five_year_pct','—')}（分层：{tr.get('level','—')}）", 9.5)
        fs = tr.get("factors") or []
        if fs:
            y -= 14
            _text(c, M, y, "主要贡献因素：" + "、".join(
                f"{f['name']}（×{f['rr']}）" for f in fs[:4]), 8.8, GRAY)

    # ---------- 建议 ----------
    y -= 30
    _rule(c, y)
    y -= 24
    _text(c, M, y, "复查与处置建议", 10, NAVY)
    y -= 16
    advice = data.get("advice") or []
    for i, a in enumerate(advice[:4]):
        _text(c, M + 4, y - i * 14, f"· {a}", 9.5)

    # ---------- 免责声明（紧跟建议，避免大面积留白） ----------
    y2 = max(M + 62, y - 108)        # 紧贴建议下方，但不压到页脚
    _box(c, M, y2, W - 2 * M, 52, fill=(0.99, 0.97, 0.94))
    _text(c, M + 8, y2 + 36, "重要声明", 8.5, (0.7, 0.35, 0.1))
    _text(c, M + 8, y2 + 22, "本报告由算法辅助生成，仅用于筛查提示，不构成医学诊断。", 8.5)
    _text(c, M + 8, y2 + 8,
          "最终诊断须由医生结合临床检查与病理结果确定。如出现红旗症状，请直接就医。", 8.5)

    # ---------- 页脚 ----------
    _text(c, M, M + 30, f"报告编号：{data.get('report_id','')}", 8, GRAY)
    _text(c, M, M + 18, f"模型版本：{data.get('model_version','v1.5')}　"
                        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}", 8, GRAY)
    c.setFont(FONT, 8)
    c.setFillColorRGB(*GRAY)
    c.drawRightString(W - M, M + 30, "口腔智护 · 金种子杯")
    c.setFillColorRGB(0, 0, 0)

    c.showPage()
    c.save()
    return out_path


if __name__ == "__main__":
    demo = {
        "report_id": "RPT-20261107-0001",
        "model_version": "v1.5",
        "patient": {"name": "张某某 / P-0001", "age": 55, "sex": "男",
                    "date": datetime.now().strftime("%Y-%m-%d")},
        "tier": "高危", "action": "建议转诊至上级医院口腔科",
        "p_high": 0.63,
        "probabilities": [0.02, 0.55, 0.05, 0.05, 0.33],
        "class_names": ["正常", "白斑", "扁平苔藓", "纤维化", "口腔癌"],
        "transformation": {
            "applicable": True, "lesion": "口腔白斑", "base_annual": 0.015,
            "multiplier": 3.0, "five_year_pct": "17.3%", "level": "高",
            "factors": [{"name": "咀嚼槟榔", "rr": 1.5}, {"name": "部位（舌腹/口底）", "rr": 2.0}],
        },
        "advice": ["建议 2 周内至上级医院口腔科就诊", "避免继续咀嚼槟榔与吸烟",
                   "就诊时携带本报告与原始照片", "若病灶增大、出血或疼痛加重，立即就医"],
    }
    p = build_report(ROOT / "results" / "demo_report.pdf", demo)
    print("已生成", p)
