"""端到端接口测试：逐个调用扩展接口，确认返回正确。"""
from __future__ import annotations

import io
import json
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8017"
ROOT = Path(__file__).resolve().parent.parent


def show(tag, r):
    ok = r.status_code < 400
    print(f"[{'OK' if ok else 'ERR'}] {tag}  HTTP {r.status_code}")
    if not ok:
        print("   ", r.text[:300])


def main() -> int:
    print("=" * 60)
    # 0 docs
    r = requests.get(f"{BASE}/docs", timeout=10)
    show("GET /docs（Swagger 界面）", r)

    # 1 红旗
    r = requests.post(f"{BASE}/triage", timeout=10, json={
        "red_flags": {"ulcer_2w": True}, "age": 55, "captured_sites": []})
    show("POST /triage 红旗", r)
    d = r.json()
    print(f"    → pathway={d['pathway']}  触发={d['red_flag']['triggered']}")
    print(f"    → 下一步：{d['next']}")

    # 2 高危因素
    r = requests.post(f"{BASE}/triage", timeout=10, json={
        "red_flags": {}, "age": 55, "betel": True, "betel_years": 12,
        "betel_per_day": 10, "smoke": True,
        "captured_sites": ["buccal_r", "buccal_l", "tongue_dorsal"]})
    show("POST /triage 高危因素", r)
    d = r.json()
    print(f"    → 风险 {d['risk']['tier']}（{d['risk']['score']} 分）  "
          f"复查：{d['risk']['interval']}")
    print(f"    → 部位：{d['sites']['hint']}")

    # 3 部位校验
    r = requests.post(f"{BASE}/sites/check", timeout=10,
                      json={"captured_sites": [k for k, _ in
                            [("buccal_r", ""), ("buccal_l", ""), ("tongue_dorsal", ""),
                             ("tongue_ventral", ""), ("palate_hard", ""),
                             ("palate_soft", ""), ("gingiva", ""), ("lip", "")]]})
    show("POST /sites/check 全齐", r)
    print("    →", r.json()["hint"])

    # 4 PDF 报告
    payload = {
        "patient": {"name": "张某某 / P-0001", "age": 55, "sex": "男"},
        "tier": "高危", "action": "建议转诊至上级医院口腔科",
        "p_high": 0.63,
        "probabilities": [0.02, 0.55, 0.05, 0.05, 0.33],
        "class_names": ["正常", "白斑", "扁平苔藓", "纤维化", "口腔癌"],
        "transformation": {
            "applicable": True, "lesion": "口腔白斑", "base_annual": 0.015,
            "multiplier": 3.0, "five_year_pct": "17.3%", "level": "高",
            "factors": [{"name": "咀嚼槟榔", "rr": 1.5},
                        {"name": "部位（舌腹/口底）", "rr": 2.0}]},
        "advice": ["建议 2 周内至上级医院口腔科就诊", "避免继续咀嚼槟榔与吸烟",
                   "就诊时携带本报告与原始照片", "若病灶增大、出血或疼痛加重，立即就医"],
    }
    r = requests.post(f"{BASE}/report", timeout=60, json=payload)
    show("POST /report 生成 PDF", r)
    if r.status_code == 200:
        out = ROOT / "results" / "api_report.pdf"
        out.write_bytes(r.content)
        print(f"    → 已保存 {out.relative_to(ROOT)}（{len(r.content)/1024:.1f} KB）")

    # 5 业务数据
    r = requests.post(f"{BASE}/patients", timeout=10, json={
        "pid": "P-0002", "name": "李某某", "age": 47, "sex": "女",
        "betel": True, "betel_years": 5})
    show("POST /patients", r)

    r = requests.post(f"{BASE}/visits", timeout=10, json={
        "pid": "P-0002", "sites": ["buccal_r", "buccal_l"],
        "ai_class": "扁平苔藓", "ai_p_high": 0.12, "tier": "中危", "risk_tier": "中"})
    show("POST /visits", r)
    vid = r.json().get("vid")

    r = requests.post(f"{BASE}/referrals", timeout=10, json={
        "vid": vid, "pid": "P-0002", "hospital": "某市第一人民医院口腔科"})
    show("POST /referrals", r)
    rid = r.json().get("rid")

    r = requests.patch(f"{BASE}/referrals/{rid}", timeout=10,
                       json={"status": "已就诊"})
    show("PATCH /referrals/{rid}", r)

    r = requests.get(f"{BASE}/followups/due", timeout=10)
    show("GET /followups/due", r)
    print(f"    → {len(r.json())} 条待随访")

    r = requests.get(f"{BASE}/stats", timeout=10)
    show("GET /stats", r)
    print("    →", json.dumps(r.json(), ensure_ascii=False))

    # 6 主推理接口仍可用
    p = ROOT / "datasets/opmd/raw/mouth_data"
    imgs = [x for x in p.rglob("*.jpg")][:1]
    if imgs:
        with open(imgs[0], "rb") as f:
            r = requests.post(f"{BASE}/predict", timeout=60,
                              files={"image": (imgs[0].name, f, "image/jpeg")},
                              params={"want_heatmap": False})
        show("POST /predict（原有推理）", r)
        if r.status_code == 200:
            d = r.json()
            print(f"    → 预测 {d.get('predicted_class_zh')}  "
                  f"高危 {d.get('p_high', 0):.3f}  档位 {d.get('tier', '—')}")

    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
