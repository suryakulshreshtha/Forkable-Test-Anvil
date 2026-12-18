from django.urls import path

from anvil.core import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("healthz", views.healthz, name="healthz"),
    path("welcome/", views.no_workspace, name="no_workspace"),
    path("workspace/switch/", views.switch_workspace, name="switch_workspace"),
    path("activity/", views.activity, name="activity"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/secret/", views.save_secret, name="save_secret"),
    path("settings/secret/<str:name>/delete/", views.delete_secret, name="delete_secret"),
    path("settings/test/<str:target>/", views.test_connection, name="test_connection"),
    path("settings/members/add/", views.add_member, name="add_member"),
    path("settings/members/<int:pk>/remove/", views.remove_member, name="remove_member"),
    path("jobs/<int:pk>/", views.job_status, name="job_status"),
    path("evidence/<path:path>", views.evidence, name="evidence"),
]
