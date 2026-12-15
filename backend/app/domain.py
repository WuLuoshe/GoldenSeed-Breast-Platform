from fastapi import HTTPException
from sqlalchemy import select
from .db import audit, one
from .schema_v1 import consent, patient, encounter, image

class Problem(HTTPException):
    def __init__(self, status, code, message):
        if status == 404 and code == "NOT_FOUND":
            message = "Resource not found"
        super().__init__(status, {"code": code, "message": message})
        self.code = code
        self.message = message

def fail(status, code, message):
    raise Problem(status, code, message)

def patient_access(actor):
    if actor.role == "screener":
        return (patient.c.owner_id == actor.id,)
    if actor.role == "patient":
        return (patient.c.id == actor.patient_id,)
    return ()

async def owned_patient(conn, actor, patient_id):
    row = await one(conn, patient, patient.c.id == patient_id, *patient_access(actor))
    if not row:
        fail(404, "NOT_FOUND", "Patient not found")
    return row

async def owned_encounter(conn, actor, encounter_id):
    row = await one(conn, encounter, encounter.c.id == encounter_id)
    if not row:
        fail(404, "NOT_FOUND", "Encounter not found")
    return row, await owned_patient(conn, actor, row.patient_id)

async def owned_image(conn, actor, image_id):
    row = await one(conn, image, image.c.id == image_id)
    if not row:
        fail(404, "NOT_FOUND", "Image not found")
    visit, person = await owned_encounter(conn, actor, row.encounter_id)
    return row, visit, person

async def require_image_consent(conn, consent_id, patient_id, *, lock=False):
    query = select(consent.c.id).where(consent.c.id == consent_id, consent.c.patient_id == patient_id,
                                       consent.c.revoked_at.is_(None))
    if lock and conn.dialect.name == "postgresql":
        query = query.with_for_update(read=True)
    if not await conn.scalar(query):
        fail(409, "CONSENT_REQUIRED", "Separate image AI consent is missing or revoked")

async def record(conn, actor, action, kind, target, **details):
    await audit(conn, actor.id, action, kind, target, **details)

def upsert(conn, table):
    if conn.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as dialect_insert
    else:
        from sqlalchemy.dialects.sqlite import insert as dialect_insert
    return dialect_insert(table)
