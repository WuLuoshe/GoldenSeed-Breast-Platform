import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from ..auth import principal, roles
from ..http_guard import JSONInputRoute
from . import contracts as C, service

router = APIRouter(prefix="/v1/kb", tags=["kb"], route_class=JSONInputRoute,
                   dependencies=[Depends(service.require_enabled)])
staff = roles("clinician", "admin", "screener")


@router.get("/documents", response_model_exclude_unset=True)
async def documents(scope: C.KbScope | None = None, q: str | None = Query(None, max_length=200),
                    tag: str | None = Query(None, max_length=24), source_type: C.KbSourceType | None = None,
                    limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=10000),
                    actor=Depends(principal)) -> C.KbDocumentListOut:
    return await asyncio.to_thread(service.listing, actor, scope, q, limit, offset, tag, source_type)


@router.get("/insights")
async def insights(actor=Depends(staff)) -> C.KbInsightsOut:
    return await asyncio.to_thread(service.insights)


@router.patch("/documents/{doc_id}", response_model_exclude_unset=True)
async def update(doc_id: UUID, data: C.KbDocumentUpdateIn, actor=Depends(staff)) -> C.KbDocumentOut:
    return await service.update(actor, doc_id, data)


@router.get("/documents/{doc_id}")
async def detail(doc_id: UUID, actor=Depends(principal)) -> C.KbDocumentOut:
    return await asyncio.to_thread(service.detail, actor, doc_id)


@router.delete("/documents/{doc_id}")
async def delete(doc_id: UUID, data: C.KbConfirmation, actor=Depends(staff)) -> C.KbDeleteOut:
    return await service.delete(actor, doc_id)


@router.post("/search")
async def search(data: C.KbSearchIn, actor=Depends(principal)) -> C.KbSearchOut:
    return await service.search_documents(actor, data)


@router.post("/embeddings/reindex")
async def reindex(data: C.KbReindexIn | None = None, actor=Depends(staff)) -> C.KbReindexOut:
    return await service.reindex_embeddings(actor, data or C.KbReindexIn())


@router.post("/documents/note", status_code=201, response_model_exclude_unset=True)
async def note(data: C.KbNoteIn, actor=Depends(staff)) -> C.KbDocumentOut:
    return await service.ingest(actor, data)


@router.post("/documents/file", status_code=201, response_model_exclude_unset=True)
async def file(data: C.KbFileIn, actor=Depends(staff)) -> C.KbDocumentOut:
    return await service.ingest(actor, data)


@router.post("/documents/url", status_code=201, response_model_exclude_unset=True)
async def url(data: C.KbUrlIn, actor=Depends(staff)) -> C.KbDocumentOut:
    return await service.ingest(actor, data)
