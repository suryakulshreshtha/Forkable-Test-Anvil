from django.contrib import admin

from anvil.planning.models import RequirementSource, TestCase, TestPlan


class SourceInline(admin.StackedInline):
    model = RequirementSource
    extra = 0


@admin.register(TestPlan)
class TestPlanAdmin(admin.ModelAdmin):
    list_display = ("title", "workspace", "status", "generator_label", "created_at")
    list_filter = ("status", "workspace")
    inlines = [SourceInline]


@admin.register(TestCase)
class TestCaseAdmin(admin.ModelAdmin):
    list_display = ("key", "title", "plan", "status", "category", "test_type")
    list_filter = ("status", "category", "test_type")
    search_fields = ("title", "key")
