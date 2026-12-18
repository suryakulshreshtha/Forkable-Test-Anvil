from django.urls import path

from anvil.planning import views

urlpatterns = [
    path("plans/", views.plan_list, name="plan_list"),
    path("plans/new/", views.plan_new, name="plan_new"),
    path("plans/<int:pk>/", views.plan_detail, name="plan_detail"),
    path("plans/<int:pk>/status/", views.plan_status, name="plan_status"),
    path("plans/<int:pk>/approve-clean/", views.plan_approve_clean, name="plan_approve_clean"),
    path("plans/<int:pk>/data/", views.plan_data, name="plan_data"),
    path("plans/<int:pk>/export/", views.plan_export, name="plan_export"),
    path("plans/<int:pk>/push/<str:tracker>/", views.plan_push, name="plan_push"),
    path("plans/<int:pk>/delete/", views.plan_delete, name="plan_delete"),
    path("plans/<int:plan_pk>/cases/new/", views.case_new, name="case_new"),
    path("cases/<int:pk>/", views.case_edit, name="case_edit"),
    path("cases/<int:pk>/status/<str:status>/", views.case_set_status, name="case_set_status"),
    path("cases/<int:pk>/script/", views.case_script, name="case_script"),
]
