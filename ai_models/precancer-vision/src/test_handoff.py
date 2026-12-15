"""模块间交接的端到端测试（模拟两个模块）。"""
from __future__ import annotations

import json

import requests

BASE = "http://127.0.0.1:8017"


def main() -> int:
    print("=" * 62)
    # 1 癌前模块：登记 + 访视
    requests.post(f"{BASE}/patients", json={
        "pid": "P-0003", "name": "王某某", "age": 58, "sex": "男",
        "betel": True, "betel_years": 15}, timeout=10)
    r = requests.post(f"{BASE}/visits", json={
        "pid": "P-0003", "sites": ["buccal_r", "buccal_l", "tongue_ventral"],
        "ai_class": "口腔白斑", "ai_p_high": 0.78,
        "tier": "高危", "risk_tier": "高"}, timeout=10)
    vid = r.json()["vid"]
    print(f"[癌前] 访视已记录 vid={vid}")

    # 2 癌前模块：打包交接
    r = requests.post(f"{BASE}/handoff/create", json={
        "vid": vid,
        "image_urls": ["http://127.0.0.1:8017/images/case1_buccal.jpg"],
        "notes": "颊黏膜白斑，边界不清，建议活检"}, timeout=10)
    d = r.json()
    hid = d["hid"]
    case = d["case"]
    print(f"[癌前] 病例包已生成 hid={hid}  case_id={case['case_id']}")
    print(f"       schema={case['schema']}  来源={case['from_module']} → {case['to_module']}")
    print(f"       患者 {case['patient']['name']} {case['patient']['age']}岁 "
          f"槟榔 {case['patient']['habits']['betel_years']} 年")
    print(f"       筛查结论 {case['screening']['ai_class']} 高危概率 "
          f"{case['screening']['ai_p_high']}")

    # 3 癌中诊断模块：拉取待处理
    r = requests.get(f"{BASE}/handoff/pending", timeout=10)
    pend = r.json()
    print(f"[诊断] 拉取到 {len(pend)} 条待处理")
    if pend:
        print(f"       case_id={pend[0]['package']['case_id']}")

    # 4 癌中诊断模块：回执
    r = requests.post(f"{BASE}/handoff/{hid}/ack", timeout=10)
    print(f"[诊断] 回执 {r.json()}")

    # 5 癌中诊断模块：回传确诊
    r = requests.post(f"{BASE}/handoff/{hid}/result", json={
        "final_dx": "口腔白斑伴中度异常增生",
        "pathology": "中度上皮异常增生",
        "stage": "癌前病变（未浸润）",
        "note": "建议手术切除 + 3 个月复查"}, timeout=10)
    print(f"[诊断] 回传结论 {r.json()}")

    # 6 癌前模块：确认闭环
    r = requests.get(f"{BASE}/handoff/{hid}", timeout=10)
    d = r.json()
    print(f"[癌前] 交接状态 {d['status']}  结论：{d['result']['final_dx']}")
    r = requests.get(f"{BASE}/handoff-stats", timeout=10)
    print(f"[统计] {json.dumps(r.json(), ensure_ascii=False)}")

    print("=" * 62)
    print("闭环验证：")
    ok = (d["status"] == "done"
          and d["result"]["final_dx"] == "口腔白斑伴中度异常增生")
    print("  去程（病例包）→ 回执 → 回程（确诊结论）→ 状态闭环：",
          "✅ 通过" if ok else "❌ 失败")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
