import asyncio

from fastapi import APIRouter, Depends, Query, Request

from ..auth import principal
from ..domain import fail
from ..http_guard import JSONInputRoute
from . import contracts as C, service


def check_query(request: Request):
    if any(k.lower().replace("-", "").replace("_", "") == "patientid" for k in request.query_params):
        fail(422, "MEMORY_PHI_REJECTED", "Patient identifiers are not accepted")


router = APIRouter(prefix="/v1/agent/memory", tags=["memory"], route_class=JSONInputRoute,
                   dependencies=[Depends(check_query)])


@router.get("/status")
async def status(actor=Depends(principal)):
    return await asyncio.to_thread(service.status, actor)


@router.get("/preferences")
async def preferences(actor=Depends(principal)) -> C.Preferences:
    return await asyncio.to_thread(service.preferences, actor)


@router.post("/preferences")
async def save_preferences(data: C.Preferences, actor=Depends(principal)) -> C.Preferences:
    return await asyncio.to_thread(service.preferences, actor, data)


@router.get("/items")
async def items(bank_id: str | None = None, kind: C.Kind | None = None,
                limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                actor=Depends(principal)):
    return await asyncio.to_thread(service.listing, actor, None if bank_id is None else [bank_id],
                                   kind, limit, offset)


@router.delete("/items/{item_id}")
async def delete(item_id: str, actor=Depends(principal)):
    return await asyncio.to_thread(service.delete, actor, item_id)


@router.post("/retain", status_code=201)
async def retain(data: C.RetainIn, actor=Depends(principal)):
    return await service.retain(actor, data)


@router.post("/recall")
async def recall(data: C.RecallIn, actor=Depends(principal)):
    return await asyncio.to_thread(service.listing, actor, data.bank_ids,
                                   limit=data.limit, query=data.query)


@router.post("/reflect")
async def reflect(data: C.ReflectIn, actor=Depends(principal)):
    return await asyncio.to_thread(service.reflect, actor, data)


@router.post("/feedback")
async def feedback(data: C.FeedbackIn, actor=Depends(principal)):
    return await asyncio.to_thread(service.feedback, actor, data)
