from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("anvil.core.urls")),
    path("", include("anvil.planning.urls")),
    path("", include("anvil.execution.urls")),
    path("", include("anvil.knowledge.urls")),
]

handler403 = "anvil.core.views.error_403"
handler404 = "anvil.core.views.error_404"
handler500 = "anvil.core.views.error_500"
