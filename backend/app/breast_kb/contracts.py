from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from pydantic import Field, StringConstraints, field_validator, model_validator
from ..contracts import Strict

KB_MAX_FILE_BYTES = 2 * 1024 * 1024
KB_MAX_NOTE_CHARS = 100_000
KB_MAX_TEXT_CHARS = 200_000
KB_MAX_CHUNKS_PER_DOC = 400
KB_MAX_DOCS = 200
KB_MAX_TOTAL_CHUNKS = 5000
KB_CHUNK_MAX = 450
KB_CHUNK_TARGET = 300
KB_CHUNK_OVERLAP = 60
KB_SNIPPET_CHARS = 360

KbScope = Literal["public", "clinical_staff"]
KbSourceType = Literal["note", "file", "url"]

class KbConfirmation(Strict):
    confirm_no_phi: Literal[True]          # explicit no-PHI acknowledgement


    @field_validator("confirm_no_phi", mode="before")
    @classmethod
    def explicit_true(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation required")
        return value


class KbBase(KbConfirmation):
    scope: KbScope = "public"
    tags: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]] \
        = Field(default_factory=list, max_length=8)


class KbNoteIn(KbBase):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    content: Annotated[str, StringConstraints(min_length=1, max_length=100_000)]

class KbDocumentUpdateIn(KbConfirmation):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    scope: KbScope | None = None
    tags: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]] | None = Field(None, max_length=8)
    content: Annotated[str, StringConstraints(min_length=1, max_length=KB_MAX_NOTE_CHARS)] | None = None

    @model_validator(mode="after")
    def require_change(self):
        fields = self.model_fields_set - {"confirm_no_phi"}
        if not fields or any(getattr(self, key) is None for key in fields):
            raise ValueError("Provide at least one non-null document field")
        return self


class KbTagCount(Strict):
    tag: str
    count: int


class KbTabCount(Strict):
    workspace_tab: str | None
    count: int


class KbInsightsOut(Strict):
    total: int
    by_scope: dict[KbScope, int]
    by_source: dict[KbSourceType, int]
    top_tags: list[KbTagCount]
    missing_kb_total: int
    missing_kb_by_tab: list[KbTabCount]


class KbFileIn(KbBase):
    filename: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    content_base64: Annotated[str, Field(min_length=4, max_length=2_800_000)]

class KbUrlIn(KbBase):
    url: Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=2048)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None

class KbSearchIn(Strict):
    kb_doc_ids: list[UUID] | None = Field(
        default=None, max_length=20, description="省略或 null 时检索全部授权文档，空列表不检索任何文档")
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    scopes: list[KbScope] | None = Field(default=None, min_length=1, max_length=2)
    limit: Annotated[int, Field(ge=1, le=10)] = 5

class KbReindexIn(Strict):
    doc_ids: list[UUID] | None = Field(default=None, max_length=20)
    limit: int = Field(default=16, ge=1, le=32)


class KbReindexOut(Strict):
    embedded: int
    skipped: int
    failed: int
    model_id: str


class KbChunkPreview(Strict):
    chunk_id: str
    ordinal: int
    locator: str
    preview: str
    char_count: int

class KbDocumentOut(Strict):
    id: UUID
    scope: KbScope
    title: str
    source_type: KbSourceType
    filename: str | None = None
    media_type: str | None = None
    source_url: str | None = None
    tags: list[str]
    chunk_count: int
    char_count: int
    created_by_role: str
    created_at: datetime
    can_delete: bool = False
    chunks: list[KbChunkPreview] | None = None   # detail endpoint only

class KbDocumentListOut(Strict):
    items: list[KbDocumentOut]
    total: int

class KbSearchHit(Strict):
    chunk_id: str
    doc_id: UUID
    title: str
    filename: str | None = None
    scope: KbScope
    locator: str
    snippet: str
    score: float
    match_score: float | None = None
    source_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime

class KbSearchOut(Strict):
    query: str
    scope_filter: list[KbScope]
    results: list[KbSearchHit]
    total: int

class KbDeleteOut(Strict):
    deleted: bool
    doc_id: UUID
