"""筛查系统扩展接口（规则 / 报告 / 随访），挂到 server.py 的 app 上。

提供：
    POST /triage              筛查路径判定（红旗 → 风险分层 → 部位校验）
    POST /sites/check         八部位完整性校验
    POST /report              生成一页 PDF 报告（返回文件）
    POST /patients            新增/更新患者
    POST /visits              记录一次访视
    POST /referrals           创建转诊
    PATCH /referrals/{rid}    更新转诊状态
    GET  /followups/due       近 7 天应随访清单
    GET  /stats               业务概览
"""
from __future__ import annotations

import base64
import io
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import handoff as hf
import screening_db as db
import triage_rules as tr
from report_pdf import build_report

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "data" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

router = APIRouter(tags=["筛查流程"])


# ---------------- 模型 ----------------
class RedFlags(BaseModel):
    ulcer_2w: bool = False
    bleeding: bool = False
    mass: bool = False
    trismus: bool = False
    dysphagia: bool = False
    lymph: bool = False


class TriageReq(BaseModel):
    red_flags: RedFlags = Field(default_factory=RedFlags)
    age: int = Field(ge=0, le=120)
    betel: bool = False
    betel_years: int = 0
    betel_per_day: int = 0
    smoke: bool = False
    alcohol: bool = False
    prior_opmd: bool = False
    family_history: bool = False
    captured_sites: list[str] = Field(default_factory=list)


class SiteReq(BaseModel):
    captured_sites: list[str]


class PatientReq(BaseModel):
    pid: str
    name: str | None = None
    age: int | None = None
    sex: str | None = None
    betel: bool = False
    betel_years: int = 0
    smoke: bool = False
    alcohol: bool = False
    prior_opmd: bool = False


class VisitReq(BaseModel):
    pid: str
    sites: list[str] = Field(default_factory=list)
    ai_class: str | None = None
    ai_p_high: float | None = None
    tier: str | None = None
    risk_tier: str | None = None


class ReferralReq(BaseModel):
    vid: int
    pid: str
    hospital: str


class ReferralPatch(BaseModel):
    status: str
    final_dx: str | None = None


class ReportReq(BaseModel):
    report_id: str | None = None
    patient: dict = Field(default_factory=dict)
    tier: str
    action: str
    p_high: float | None = None
    probabilities: list[float] | None = None
    class_names: list[str] | None = None
    transformation: dict | None = None
    advice: list[str] = Field(default_factory=list)
    image_base64: str | None = None
    model_version: str = "v1.5"


# ---------------- 规则接口 ----------------
@router.post("/triage", summary="筛查路径判定")
def post_triage(req: TriageReq):
    out = tr.triage(
        red_flags=req.red_flags.model_dump(),
        age=req.age, betel=req.betel, betel_years=req.betel_years,
        betel_per_day=req.betel_per_day, smoke=req.smoke, alcohol=req.alcohol,
        prior_opmd=req.prior_opmd, family_history=req.family_history,
        captured_sites=req.captured_sites,
    )
    return out


@router.post("/sites/check", summary="八部位完整性校验")
def post_sites(req: SiteReq):
    return tr.check_sites(req.captured_sites)


@router.get("/sites/list", summary="八部位清单")
def get_sites():
    return [{"key": k, "name": n} for k, n in tr.SITES]


@router.get("/red-flags/list", summary="红旗症状清单")
def get_flags():
    return [{"key": k, "name": v} for k, v in tr.RED_FLAGS.items()]


# ---------------- 报告 ----------------
@router.post("/report", summary="生成 PDF 报告")
def post_report(req: ReportReq):
    rid = req.report_id or f"RPT-{date.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    img_path = None
    if req.image_base64:
        try:
            raw = base64.b64decode(req.image_base64.split(",")[-1])
            img_path = REPORT_DIR / f"{rid}.jpg"
            img_path.write_bytes(raw)
        except Exception as e:
            raise HTTPException(400, f"图片解析失败：{e}")

    data = {
        "report_id": rid,
        "model_version": req.model_version,
        "patient": req.patient,
        "tier": req.tier,
        "action": req.action,
        "p_high": req.p_high,
        "probabilities": req.probabilities,
        "class_names": req.class_names or ["正常", "白斑", "扁平苔藓", "纤维化", "口腔癌"],
        "transformation": req.transformation or {},
        "advice": req.advice,
    }
    out = build_report(REPORT_DIR / f"{rid}.pdf", data,
                       str(img_path) if img_path else None)
    return FileResponse(str(out), media_type="application/pdf",
                        filename=f"{rid}.pdf")


# ---------------- 业务数据 ----------------
@router.post("/patients", summary="新增/更新患者")
def post_patient(req: PatientReq):
    c = db.conn()
    try:
        db.upsert_patient(c, req.model_dump())
        c.commit()
        return {"ok": True, "pid": req.pid}
    finally:
        c.close()


@router.post("/visits", summary="记录一次访视")
def post_visit(req: VisitReq):
    c = db.conn()
    try:
        vid = db.add_visit(c, req.model_dump())
        c.commit()
        return {"ok": True, "vid": vid}
    finally:
        c.close()


@router.post("/referrals", summary="创建转诊")
def post_referral(req: ReferralReq):
    c = db.conn()
    try:
        rid = db.create_referral(c, req.vid, req.pid, req.hospital)
        db.schedule_followup(c, req.pid, 14, "转诊后 2 周确认是否就诊")
        c.commit()
        return {"ok": True, "rid": rid}
    finally:
        c.close()


@router.patch("/referrals/{rid}", summary="更新转诊状态")
def patch_referral(rid: int, req: ReferralPatch):
    if req.status not in ("待就诊", "已就诊", "已确诊", "失访"):
        raise HTTPException(400, "status 只能是：待就诊 / 已就诊 / 已确诊 / 失访")
    c = db.conn()
    try:
        db.update_referral(c, rid, req.status, req.final_dx)
        c.commit()
        return {"ok": True, "rid": rid, "status": req.status}
    finally:
        c.close()


@router.get("/followups/due", summary="近 7 天应随访")
def get_due():
    c = db.conn()
    try:
        return db.due_followups(c, 7)
    finally:
        c.close()


@router.post("/referrals/mark-lost", summary="标记失访（超 30 天未就诊）")
def post_mark_lost(stale_days: int = 30):
    c = db.conn()
    try:
        n = db.mark_lost(c, stale_days)
        c.commit()
        return {"ok": True, "marked": n}
    finally:
        c.close()


@router.get("/stats", summary="业务概览")
def get_stats():
    c = db.conn()
    try:
        return db.stats(c)
    finally:
        c.close()


# ---------------- 模块间交接（癌前 → 癌中诊断） ----------------
class HandoffReq(BaseModel):
    vid: int
    image_urls: list[str] = Field(default_factory=list)
    notes: str = ""


class HandoffResult(BaseModel):
    final_dx: str
    pathology: str | None = None
    stage: str | None = None
    note: str | None = None


@router.post("/handoff/create", summary="生成病例包并交给癌中诊断模块")
def post_handoff_create(req: HandoffReq):
    c = hf.conn()
    try:
        hid = hf.enqueue(c, req.vid, req.image_urls, req.notes)
        return {"ok": True, "hid": hid, "case": hf.get(c, hid)["package"]}
    except ValueError as e:
        raise HTTPException(404, str(e))
    finally:
        c.close()


@router.get("/handoff/pending", summary="诊断模块拉取待接收病例")
def get_handoff_pending(limit: int = 20):
    c = hf.conn()
    try:
        return hf.pending(c, limit)
    finally:
        c.close()


@router.post("/handoff/{hid}/ack", summary="诊断模块回执（已接收）")
def post_handoff_ack(hid: int):
    c = hf.conn()
    try:
        if not hf.ack(c, hid):
            raise HTTPException(409, "该病例不存在或已被接收")
        return {"ok": True, "hid": hid, "status": "acked"}
    finally:
        c.close()


@router.post("/handoff/{hid}/result", summary="诊断模块回传确诊结论")
def post_handoff_result(hid: int, req: HandoffResult):
    c = hf.conn()
    try:
        if not hf.put_result(c, hid, req.model_dump(exclude_none=True)):
            raise HTTPException(404, f"交接 {hid} 不存在")
        return {"ok": True, "hid": hid, "status": "done"}
    finally:
        c.close()


@router.get("/handoff/{hid}", summary="查询交接状态与病例包")
def get_handoff(hid: int):
    c = hf.conn()
    try:
        d = hf.get(c, hid)
        if d is None:
            raise HTTPException(404, f"交接 {hid} 不存在")
        return d
    finally:
        c.close()


@router.get("/handoff-stats", summary="交接概览")
def get_handoff_stats():
    c = hf.conn()
    try:
        return hf.stats(c)
    finally:
        c.close()
