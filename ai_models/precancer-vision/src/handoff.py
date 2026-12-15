"""模块间交接：癌前识别 → 癌中诊断（去程）与诊断结论回传（回程）。

设计要点
--------
1. **转诊对象不是“医院”，而是“下一模块”**：本模块把病例打包成标准病例包，
   放入交接队列，癌中诊断模块拉取处理。
2. **双向**：去程送病例包，回程拿确诊结论。回程数据同时成为
   随访结局（final_dx），可用于校准恶变风险评分。
3. **两种接入方式**，对方任选：
   - 轮询：`GET /handoff/pending` 拉取
   - 推送：配置 `DIAG_WEBHOOK_URL`，入队时自动 POST 通知
4. **必须有回执**：对方 ack 之后状态才变成“已接收”，否则我们会一直重发。

状态机：pending（待接收） → acked（已接收） → done（已出结论）

用法：python src/handoff.py --demo
"""
from __future__ import annotations

import json
import os
import sqlite3
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "screening.db"
WEBHOOK = os.environ.get("DIAG_WEBHOOK_URL", "").strip()
TOKEN = os.environ.get("HANDOFF_TOKEN", "").strip()

SCHEMA = """
CREATE TABLE IF NOT EXISTS handoff (
    hid          INTEGER PRIMARY KEY AUTOINCREMENT,
    vid          INTEGER,
    pid          TEXT,
    target       TEXT DEFAULT 'diagnosis_module',
    status       TEXT DEFAULT 'pending',      -- pending / acked / done
    payload      TEXT,                        -- 病例包（JSON）
    created_at   TEXT,
    ack_at       TEXT,
    result       TEXT,                        -- 回传结论（JSON）
    result_at    TEXT
);
"""


def conn() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


# ---------------- 病例包 ----------------
def build_package(c: sqlite3.Connection, vid: int, image_urls: list[str] | None = None,
                  notes: str = "") -> dict:
    """从一次访视生成标准病例包。"""
    v = c.execute("SELECT * FROM visit WHERE vid=?", (vid,)).fetchone()
    if v is None:
        raise ValueError(f"访视 {vid} 不存在")
    p = c.execute("SELECT * FROM patient WHERE pid=?", (v["pid"],)).fetchone()

    return {
        "schema": "hut.oral.handoff/v1",
        "case_id": f"C-{date.today():%Y%m%d}-{vid:04d}",
        "from_module": "precancer_screening",
        "to_module": "diagnosis_module",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        # ---- 患者 ----
        "patient": {
            "pid": v["pid"],
            "name": (p["name"] if p else None),
            "age": (p["age"] if p else None),
            "sex": (p["sex"] if p else None),
            "habits": {
                "betel": bool(p["betel"]) if p else False,
                "betel_years": (p["betel_years"] if p else 0),
                "smoke": bool(p["smoke"]) if p else False,
                "alcohol": bool(p["alcohol"]) if p else False,
            },
            "prior_opmd": bool(p["prior_opmd"]) if p else False,
        },
        # ---- 本次筛查结论 ----
        "screening": {
            "visit_date": v["visit_date"],
            "sites_captured": [s for s in (v["sites"] or "").split(",") if s],
            "ai_class": v["ai_class"],
            "ai_p_high": v["ai_p_high"],
            "tier": v["tier"],
            "risk_tier": v["risk_tier"],
            "report_path": v["report_path"],
        },
        # ---- 影像 ----
        "images": image_urls or [],
        # ---- 给诊断模块的提示 ----
        "hints": {
            "refable": bool(v["tier"] in ("中危", "高危")),
            "note": notes or "癌前筛查提示需进一步检查，请结合临床与必要活检。",
        },
        # ---- 免责 ----
        "disclaimer": "本病例包由筛查模块生成，结论仅为筛查提示，不构成诊断。",
    }


def enqueue(c: sqlite3.Connection, vid: int, image_urls: list[str] | None = None,
            notes: str = "") -> int:
    pkg = build_package(c, vid, image_urls, notes)
    cur = c.execute("""INSERT INTO handoff(vid,pid,status,payload,created_at)
                       VALUES(?,?, 'pending', ?, ?)""",
                    (vid, pkg["patient"]["pid"], json.dumps(pkg, ensure_ascii=False),
                     datetime.now().isoformat(timespec="seconds")))
    hid = int(cur.lastrowid)
    c.commit()
    _notify(hid, pkg)
    return hid


def _notify(hid: int, pkg: dict) -> None:
    """可选的 webhook 推送；对方没配置就静默跳过。"""
    if not WEBHOOK:
        return
    try:
        body = json.dumps({"hid": hid, "case": pkg}, ensure_ascii=False).encode()
        req = urllib.request.Request(
            WEBHOOK, data=body, method="POST",
            headers={"Content-Type": "application/json",
                     **({"X-Handoff-Token": TOKEN} if TOKEN else {})})
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        pass          # 推送失败不影响入队，对方可以改为轮询


def pending(c: sqlite3.Connection, limit: int = 20) -> list[dict]:
    rows = c.execute("""SELECT hid,vid,pid,payload,created_at FROM handoff
                        WHERE status='pending' ORDER BY hid LIMIT ?""", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["package"] = json.loads(d.pop("payload") or "{}")
        out.append(d)
    return out


def ack(c: sqlite3.Connection, hid: int) -> bool:
    cur = c.execute("""UPDATE handoff SET status='acked', ack_at=?
                       WHERE hid=? AND status='pending'""",
                    (datetime.now().isoformat(timespec="seconds"), hid))
    c.commit()
    return cur.rowcount > 0


def put_result(c: sqlite3.Connection, hid: int, result: dict) -> bool:
    """诊断模块回传结论：写 handoff，同时回写转诊与随访。"""
    row = c.execute("SELECT vid,pid FROM handoff WHERE hid=?", (hid,)).fetchone()
    if row is None:
        return False
    now = datetime.now().isoformat(timespec="seconds")
    c.execute("""UPDATE handoff SET status='done', result=?, result_at=?
                 WHERE hid=?""", (json.dumps(result, ensure_ascii=False), now, hid))

    dx = result.get("final_dx") or result.get("diagnosis")
    # 回写转诊记录
    c.execute("""UPDATE referral SET status='已确诊', final_dx=?, updated_at=?
                 WHERE pid=? AND status IN ('待就诊','已就诊')""",
              (dx, now, row["pid"]))
    # 依据结论安排随访
    if dx:
        c.execute("""INSERT INTO followup(pid,due_date,note) VALUES(?,?,?)""",
                  (row["pid"], (date.today().replace(year=date.today().year + 1)).isoformat(),
                   f"确诊后年度复查（{dx}）"))
    c.commit()
    return True


def get(c: sqlite3.Connection, hid: int) -> dict | None:
    r = c.execute("SELECT * FROM handoff WHERE hid=?", (hid,)).fetchone()
    if r is None:
        return None
    d = dict(r)
    d["package"] = json.loads(d.get("payload") or "{}")
    d["result"] = json.loads(d["result"]) if d.get("result") else None
    d.pop("payload", None)
    return d


def stats(c: sqlite3.Connection) -> dict:
    q = lambda s: c.execute(s).fetchone()[0]
    return {"待接收": q("SELECT COUNT(*) FROM handoff WHERE status='pending'"),
            "已接收": q("SELECT COUNT(*) FROM handoff WHERE status='acked'"),
            "已出结论": q("SELECT COUNT(*) FROM handoff WHERE status='done'")}


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    c = conn()
    if a.demo:
        v = c.execute("SELECT vid FROM visit ORDER BY vid DESC LIMIT 1").fetchone()
        if v is None:
            print("没有访视记录，请先运行 screening_db.py --demo")
            return 1
        hid = enqueue(c, v["vid"], ["http://127.0.0.1:8017/images/sample.jpg"])
        print("已入队 hid =", hid)
        print("待接收：", pending(c, 5)[0]["package"]["case_id"])
        ack(c, hid)
        print("回执后状态：", get(c, hid)["status"])
        put_result(c, hid, {"final_dx": "口腔白斑伴轻-中度异常增生",
                            "pathology": "轻-中度异常增生", "stage": "无",
                            "note": "建议 3 个月复查"})
        print("回传后：", stats(c))
        print("转诊记录：", dict(c.execute(
            "SELECT status, final_dx FROM referral ORDER BY rid DESC LIMIT 1").fetchone()))
    else:
        print(stats(c))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
