"""Knowledge base documents, split into chunks with embeddings for retrieval (RAG)."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from anvil.core.models import Workspace


class KnowledgeDocument(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=200)
    source_name = models.CharField(max_length=300, blank=True)
    text = models.TextField()
    embedding_model = models.CharField(max_length=60, blank=True)
    chunk_count = models.PositiveIntegerField(default=0)
    indexed = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title


class KnowledgeChunk(models.Model):
    document = models.ForeignKey(KnowledgeDocument, on_delete=models.CASCADE, related_name="chunks")
    ordinal = models.PositiveIntegerField()
    text = models.TextField()
    embedding = models.JSONField(default=list)

    class Meta:
        ordering = ["document_id", "ordinal"]

    def __str__(self) -> str:
        return f"{self.document.title} #{self.ordinal}"
