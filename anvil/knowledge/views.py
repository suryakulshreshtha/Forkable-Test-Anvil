from __future__ import annotations

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from anvil.core.activity import log_activity
from anvil.core.permissions import require_role
from anvil.core.queue import enqueue
from anvil.knowledge.models import KnowledgeDocument
from anvil.knowledge.services import search
from anvil.planning.ingest import ALLOWED_EXTENSIONS, IngestError, extract_text


class DocumentForm(forms.Form):
    title = forms.CharField(max_length=200, required=False, help_text="Defaults to the file name")
    file = forms.FileField(
        required=False, widget=forms.ClearableFileInput(attrs={"accept": ",".join(sorted(ALLOWED_EXTENSIONS))})
    )
    text = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 5}),
        required=False,
        help_text="...or paste text such as a glossary or business rules",
    )

    def clean(self):
        data = super().clean() or {}
        if not data.get("file") and not (data.get("text") or "").strip():
            raise forms.ValidationError("Upload a file or paste some text.")
        return data


@require_role("viewer")
def knowledge_index(request):
    form = DocumentForm()
    documents = KnowledgeDocument.objects.filter(workspace=request.workspace)
    return render(request, "knowledge/index.html", {"form": form, "documents": documents})


@require_role("engineer")
@require_POST
def knowledge_upload(request):
    form = DocumentForm(request.POST, request.FILES)
    if not form.is_valid():
        for errors in form.errors.values():
            messages.error(request, str(errors[0]))
        return redirect("knowledge")
    upload = form.cleaned_data.get("file")
    try:
        text = extract_text(upload.name, upload.read()) if upload else form.cleaned_data["text"].strip()
    except IngestError as exc:
        messages.error(request, str(exc))
        return redirect("knowledge")
    title = form.cleaned_data["title"] or (upload.name if upload else text[:60])
    document = KnowledgeDocument.objects.create(
        workspace=request.workspace,
        title=title,
        source_name=upload.name if upload else "pasted text",
        text=text,
        created_by=request.user,
    )
    enqueue("index_document", {"document_id": document.pk}, workspace=request.workspace)
    log_activity(request.workspace, request.user, "kb.added", f"Added '{title}' to the knowledge base", document)
    messages.success(request, f"'{title}' added. It is being indexed in the background.")
    return redirect("knowledge")


@require_role("engineer")
@require_POST
def knowledge_delete(request, pk: int):
    document = get_object_or_404(KnowledgeDocument, pk=pk, workspace=request.workspace)
    document.delete()
    messages.success(request, f"Removed '{document.title}'.")
    return redirect("knowledge")


@require_role("viewer")
def knowledge_search(request):
    query = request.GET.get("q", "").strip()
    try:
        hits = search(request.workspace, query, 6) if query else []
        error = ""
    except Exception as exc:  # embedding provider errors shown inline
        hits, error = [], str(exc)
    return render(request, "knowledge/partials/search_results.html", {"hits": hits, "query": query, "error": error})
