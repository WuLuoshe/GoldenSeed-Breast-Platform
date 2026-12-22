from uuid import UUID

from fastapi import APIRouter, Depends

from ..auth import principal
from ..http_guard import JSONInputRoute
from . import service
from .contracts import AgentQueryIn, AgentResponse, AgentStatusOut

router = APIRouter(prefix="/v1/agent", tags=["agent"], route_class=JSONInputRoute)


@router.get("/status")
async def status(patient_id: UUID | None = None, actor=Depends(principal)) -> AgentStatusOut:
    return await service.status(actor, patient_id)


@router.post("/query")
async def query(data: AgentQueryIn, actor=Depends(principal)) -> AgentResponse:
    return await service.query(actor, data)
