"""Split documents into chunks, embed them, and search them (background job ``index_document``)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.db import transaction

from anvil.ai.embeddings import cosine, embed_texts, hashing_embed
from anvil.core.models import Job
from anvil.core.queue import register
from anvil.knowledge.models import KnowledgeChunk, KnowledgeDocument

CHUNK_CHARS = 1200
OVERLAP_CHARS = 150


def chunk_text(text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Split on paragraph boundaries into chunks of roughly *size* characters."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        while len(paragraph) > size:
            head, paragraph = paragraph[:size], paragraph[size - overlap :]
            if current:
                chunks.append(current)
                current = ""
            chunks.append(head)
        if len(current) + len(paragraph) + 2 <= size:
            current = f"{current}\n\n{paragraph}" if current else paragraph
        else:
            if current:
                chunks.append(current)
            tail = current[-overlap:] if current else ""
            current = f"{tail}\n\n{paragraph}".strip() if tail else paragraph
    if current:
        chunks.append(current)
    return chunks


@register("index_document")
def handle_index(job: Job) -> None:
    document = KnowledgeDocument.objects.select_related("workspace__config").get(pk=job.payload["document_id"])
    index_document(document)


@transaction.atomic
def index_document(document: KnowledgeDocument) -> int:
    pieces = chunk_text(document.text)
    vectors, model = embed_texts(document.workspace, pieces)
    document.chunks.all().delete()
    KnowledgeChunk.objects.bulk_create(
        KnowledgeChunk(document=document, ordinal=i, text=piece, embedding=vector)
        for i, (piece, vector) in enumerate(zip(pieces, vectors, strict=True))
    )
    document.chunk_count = len(pieces)
    document.embedding_model = model
    document.indexed = True
    document.save(update_fields=["chunk_count", "embedding_model", "indexed"])
    return len(pieces)


@dataclass
class Hit:
    document_id: int
    title: str
    text: str
    score: float


def search(workspace, query: str, limit: int = 5) -> list[Hit]:
    """Return the chunks most similar to *query*, best first."""
    if not query.strip():
        return []
    chunks = KnowledgeChunk.objects.filter(document__workspace=workspace, document__indexed=True).select_related(
        "document"
    )
    by_model: dict[str, list[KnowledgeChunk]] = {}
    for chunk in chunks:
        by_model.setdefault(chunk.document.embedding_model, []).append(chunk)
    hits: list[Hit] = []
    for model, group in by_model.items():
        if model.startswith("openai:"):
            vectors, _ = embed_texts(workspace, [query])
            query_vector = vectors[0]
        else:
            query_vector = hashing_embed(query)
        for chunk in group:
            score = cosine(query_vector, chunk.embedding)
            if score > 0.05:
                hits.append(Hit(chunk.document_id, chunk.document.title, chunk.text, round(score, 3)))
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:limit]
