"""筛查业务数据模型（SQLite）：患者 / 访视 / 转诊 / 随访。

设计目标：为“筛查—转诊—随访”闭环提供后端骨架。
无需前端即可使用；前端接入后直接调用 api_extra.py 的接口。

状态机（转诊）：
    待就诊 → 已就诊 → 已确诊
                 └→ 失访（超过 30 天未就诊）

用法：python src/screening_db.py --demo
"""
from __future__ import annotations

import argparse
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "screening.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS patient (
    pid          TEXT PRIMARY KEY,
    name         TEXT,
    age          INTEGER,
    sex          TEXT,
    betel        INTEGER DEFAULT 0,
    betel_years  INTEGER DEFAULT 0,
    smoke        INTEGER DEFAULT 0,
    alcohol      INTEGER DEFAULT 0,
    prior_opmd   INTEGER DEFAULT 0,
    created_at   TEXT
);
CREATE TABLE IF NOT EXISTS visit (
    vid          INTEGER PRIMARY KEY AUTOINCREMENT,
    pid          TEXT NOT NULL,
    visit_date   TEXT,
    sites        TEXT,           -- 逗号分隔的已采集部位
    ai_class     TEXT,
    ai_p_high    REAL,
    tier         TEXT,
    risk_tier    TEXT,
    report_path  TEXT,
    created_at   TEXT,
    FOREIGN KEY(pid) REFERENCES patient(pid)
);
CREATE TABLE IF NOT EXISTS referral (
    rid          INTEGER PRIMARY KEY AUTOINCREMENT,
    vid          INTEGER,
    pid          TEXT,
    issued_at    TEXT,
    hospital     TEXT,
    status       TEXT DEFAULT '待就诊',   -- 待就诊/已就诊/已确诊/失访
    visited_at   TEXT,
    final_dx     TEXT,                   -- 上级医院诊断
    updated_at   TEXT,
    FOREIGN KEY(vid) REFERENCES visit(vid)
);
CREATE TABLE IF NOT EXISTS followup (
    fid          INTEGER PRIMARY KEY AUTOINCREMENT,
    pid          TEXT,
    due_date     TEXT,
    done_date    TEXT,
    outcome      TEXT,
    note         TEXT,
    FOREIGN KEY(pid) REFERENCES patient(pid)
);
"""


def conn() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def upsert_patient(c, p: dict) -> None:
    c.execute("""INSERT INTO patient(pid,name,age,sex,betel,betel_years,smoke,alcohol,
                 prior_opmd,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)
                 ON CONFLICT(pid) DO UPDATE SET
                 name=excluded.name, age=excluded.age, sex=excluded.sex,
                 betel=excluded.betel, betel_years=excluded.betel_years,
                 smoke=excluded.smoke, alcohol=excluded.alcohol,
                 prior_opmd=excluded.prior_opmd""",
              (p["pid"], p.get("name"), p.get("age"), p.get("sex"),
               int(p.get("betel", 0)), p.get("betel_years", 0),
               int(p.get("smoke", 0)), int(p.get("alcohol", 0)),
               int(p.get("prior_opmd", 0)), datetime.now().isoformat(timespec="seconds")))


def add_visit(c, v: dict) -> int:
    cur = c.execute("""INSERT INTO visit(pid,visit_date,sites,ai_class,ai_p_high,tier,
                       risk_tier,report_path,created_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (v["pid"], v.get("visit_date", date.today().isoformat()),
                     ",".join(v.get("sites", [])), v.get("ai_class"), v.get("ai_p_high"),
                     v.get("tier"), v.get("risk_tier"), v.get("report_path"),
                     datetime.now().isoformat(timespec="seconds")))
    return int(cur.lastrowid)


def create_referral(c, vid: int, pid: str, hospital: str) -> int:
    cur = c.execute("""INSERT INTO referral(vid,pid,issued_at,hospital,status,updated_at)
                       VALUES(?,?,?,?, '待就诊', ?)""",
                    (vid, pid, date.today().isoformat(), hospital,
                     datetime.now().isoformat(timespec="seconds")))
    return int(cur.lastrowid)


def update_referral(c, rid: int, status: str, final_dx: str | None = None) -> None:
    c.execute("""UPDATE referral SET status=?, visited_at=?, final_dx=COALESCE(?,final_dx),
                 updated_at=? WHERE rid=?""",
              (status, date.today().isoformat() if status != "待就诊" else None,
               final_dx, datetime.now().isoformat(timespec="seconds"), rid))


def schedule_followup(c, pid: str, days: int, note: str = "") -> None:
    due = (date.today() + timedelta(days=days)).isoformat()
    c.execute("INSERT INTO followup(pid,due_date,note) VALUES(?,?,?)", (pid, due, note))


def mark_lost(c, stale_days: int = 30) -> int:
    """把超过 N 天仍“待就诊”的转诊标为失访。"""
    cutoff = (date.today() - timedelta(days=stale_days)).isoformat()
    cur = c.execute("""UPDATE referral SET status='失访',
                       updated_at=? WHERE status='待就诊' AND issued_at < ?""",
                    (datetime.now().isoformat(timespec="seconds"), cutoff))
    return cur.rowcount


def due_followups(c, within_days: int = 7) -> list[dict]:
    horizon = (date.today() + timedelta(days=within_days)).isoformat()
    rows = c.execute("""SELECT f.*, p.name FROM followup f LEFT JOIN patient p ON p.pid=f.pid
                        WHERE f.done_date IS NULL AND f.due_date <= ? ORDER BY f.due_date""",
                     (horizon,)).fetchall()
    return [dict(r) for r in rows]


def stats(c) -> dict:
    q = lambda s, *a: c.execute(s, a).fetchone()[0]
    return {
        "患者数": q("SELECT COUNT(*) FROM patient"),
        "访视数": q("SELECT COUNT(*) FROM visit"),
        "转诊数": q("SELECT COUNT(*) FROM referral"),
        "已确诊": q("SELECT COUNT(*) FROM referral WHERE status='已确诊'"),
        "失访": q("SELECT COUNT(*) FROM referral WHERE status='失访'"),
        "待随访": q("SELECT COUNT(*) FROM followup WHERE done_date IS NULL"),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args()
    c = conn()
    if args.demo:
        upsert_patient(c, {"pid": "P-0001", "name": "张某某", "age": 55, "sex": "男",
                           "betel": 1, "betel_years": 12, "smoke": 1})
        vid = add_visit(c, {"pid": "P-0001", "sites": ["buccal_r", "buccal_l"],
                            "ai_class": "白斑", "ai_p_high": 0.63, "tier": "高危",
                            "risk_tier": "高"})
        rid = create_referral(c, vid, "P-0001", "某市第一人民医院口腔科")
        schedule_followup(c, "P-0001", 14, "转诊后 2 周确认是否就诊")
        update_referral(c, rid, "已就诊")
        c.commit()
        print("演示数据写入完成：", stats(c))
        print("7 天内应随访：", due_followups(c))
    else:
        print(stats(c))
    c.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
