from django.urls import path

from anvil.execution import views

urlpatterns = [
    path("plans/<int:pk>/run/", views.run_plan, name="run_plan"),
    path("runs/", views.run_list, name="run_list"),
    path("runs/<int:pk>/", views.run_detail, name="run_detail"),
    path("runs/<int:pk>/progress/", views.run_progress, name="run_progress"),
    path("results/<int:pk>/", views.result_detail, name="result_detail"),
    path("results/<int:pk>/cause/", views.result_cause, name="result_cause"),
    path("results/<int:pk>/bug/<str:tracker>/", views.result_file_bug, name="result_file_bug"),
    path("results/<int:pk>/manual/", views.result_manual, name="result_manual"),
    path("results/<int:pk>/console/", views.result_console, name="result_console"),
    path("bugs/", views.bugs, name="bugs"),
]
