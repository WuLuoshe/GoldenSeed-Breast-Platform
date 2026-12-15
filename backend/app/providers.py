import asyncio
from typing import Protocol

from . import settings as cfg
from .fixtures import SYNTHETIC
from .storage import storage, unseal
from hashlib import sha256

class InferenceProvider(Protocol):
    async def submit(self, task_input: dict) -> object: ...
    async def get_result(self, task_handle: object) -> dict: ...

async def read_local(asset):
    lane, key = unseal(asset["image_id"], asset["sealed_ref"])
    return await storage().get(lane,key)

async def simulate(job):
    kind = job["kind"]
    if kind == "quality_check":
        dark = SYNTHETIC.get(sha256(await read_local(job["image"])).hexdigest()) == "dark"
        return {"sharpness": .91, "exposure": .05 if dark else .88,
                "exposure_issue": "underexposed" if dark else "none",
                "occlusion": .9, "composition": .94, "passed": not dark,
                "simulated": True}
    if kind == "lesion_detection":
        risk = "high" if SYNTHETIC.get(sha256(await read_local(job["image"])).hexdigest()) == "high" else "low"
        return {"risk": risk, "findings": [], "simulated": True}
    if kind == "longitudinal_compare":
        # Verify that both inputs resolve. The placeholder makes no measurement.
        await read_local(job["baseline"])
        await read_local(job["followup"])
        return {"baseline_image_id": job["baseline"]["image_id"], "followup_image_id": job["followup"]["image_id"],
                "registration_quality": .75, "change_summary": {"area_change_percent": None,
                "morphology_tags": ["simulated", "not_measured"]},
                "clinical_note": "仅模拟可比性；未测量病灶变化，须由医生核实。", "simulated": True}
    raise ValueError("Unsupported provider task")

class LocalStub:
    name = "local_stub"
    async def submit(self, task_input):
        return task_input
    async def get_result(self, task_handle):
        return await simulate(task_handle)

class HospitalSimulation:
    """In-process node boundary. The mock gateway returns structured results only."""
    name = "hospital_sim"
    async def submit(self, task_input):
        # A real adapter will submit only node-local references; no pixel upload.
        return asyncio.create_task(self._node(task_input))
    async def _node(self, task_input):
        await asyncio.sleep(.05)
        return await simulate(task_input)
    async def get_result(self, task_handle):
        return await task_handle

def provider():
    return {"local_stub": LocalStub, "hospital_sim": HospitalSimulation}[cfg.PROVIDER]()
