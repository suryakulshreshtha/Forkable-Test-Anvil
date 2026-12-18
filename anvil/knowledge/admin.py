from django.contrib import admin

from anvil.knowledge.models import KnowledgeDocument


@admin.register(KnowledgeDocument)
class KnowledgeDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "workspace", "chunk_count", "indexed", "embedding_model", "created_at")
