from django.contrib import admin

from anvil.core.models import ActivityLog, Job, Membership, Secret, WorkerHeartbeat, Workspace, WorkspaceSettings


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 1


@admin.register(Workspace)
class WorkspaceAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "created_at")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [MembershipInline]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        WorkspaceSettings.objects.get_or_create(workspace=obj)


@admin.register(Secret)
class SecretAdmin(admin.ModelAdmin):
    list_display = ("workspace", "name", "display", "updated_at", "updated_by")
    readonly_fields = ("workspace", "name", "last4", "updated_at", "updated_by")
    exclude = ("token",)

    def has_add_permission(self, request):
        return False  # add secrets from the app's Settings page so they are encrypted


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("pk", "kind", "status", "attempts", "workspace", "created_at", "finished_at")
    list_filter = ("status", "kind")
    readonly_fields = ("created_at", "finished_at", "locked_at", "locked_by")


admin.site.register(ActivityLog, list_display=("created_at", "workspace", "user", "verb", "message"))
admin.site.register(WorkerHeartbeat, list_display=("worker_id", "last_seen", "current_job"))
admin.site.register(WorkspaceSettings)
admin.site.site_header = "Forkable-Test-Anvil admin"
admin.site.site_title = "Anvil admin"
