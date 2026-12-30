from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from ..auth import principal
from ..http_guard import JSONInputRoute
from . import sessions


def reject_patient_id(request: Request):
    if "patient_id" in request.query_params:
        sessions.reject_phi()


router = APIRouter(prefix="/v1/agent/sessions", tags=["agent"], route_class=JSONInputRoute,
                   dependencies=[Depends(reject_patient_id)])


@router.post("", status_code=201)
def create_session(data: sessions.SessionCreateIn, actor=Depends(principal)) -> sessions.SessionOut:
    return sessions.create(actor, data)


@router.get("")
def list_sessions(limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0, le=10000),
                  actor=Depends(principal)) -> sessions.SessionListOut:
    return sessions.list_sessions(actor, limit, offset)


@router.get("/{session_id}")
def get_session(session_id: UUID, actor=Depends(principal)) -> sessions.SessionDetailOut:
    return sessions.detail(actor, str(session_id))


@router.post("/{session_id}/messages", status_code=201)
def append_message(session_id: UUID, data: sessions.SessionMessageIn,
                   actor=Depends(principal)) -> sessions.SessionMessageOut:
    return sessions.append(actor, str(session_id), data)


@router.delete("/{session_id}")
def delete_session(session_id: UUID, actor=Depends(principal)) -> sessions.SessionDeleted:
    return sessions.delete(actor, str(session_id))
