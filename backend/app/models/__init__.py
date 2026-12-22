"""SQLAlchemy ORM models registered with Base.metadata."""

from app.models.book import Book, Chapter, Edition, Volume
from app.models.ingestion import IngestionStagingRecord
from app.models.knowledge import Page, PageAnchor, Passage, PassagePage, PassageRelation
from app.models.retrieval import PassageEmbedding
from app.models.source import Document, Source
from app.models.system import AuditEvent, SystemMetadata

__all__ = [
    "AuditEvent",
    "Book",
    "Chapter",
    "Document",
    "Edition",
    "IngestionStagingRecord",
    "Page",
    "PageAnchor",
    "Passage",
    "PassageEmbedding",
    "PassagePage",
    "PassageRelation",
    "Source",
    "SystemMetadata",
    "Volume",
]
