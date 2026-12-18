from django.contrib import admin

from anvil.execution.models import BugLink, CaseResult, Run


@admin.register(Run)
class RunAdmin(admin.ModelAdmin):
    list_display = ("pk", "plan", "status", "created_at", "finished_at")
    list_filter = ("status",)


@admin.register(CaseResult)
class CaseResultAdmin(admin.ModelAdmin):
    list_display = ("run", "case", "status", "failure_kind", "confirmed_cause", "duration_ms")
    list_filter = ("status", "failure_kind", "confirmed_cause")


admin.site.register(BugLink, list_display=("external_id", "tracker", "result", "reused_existing", "created_at"))
