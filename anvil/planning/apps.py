from django.apps import AppConfig


class PlanningConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "anvil.planning"
    label = "planning"
    verbose_name = "Test plans and cases"
