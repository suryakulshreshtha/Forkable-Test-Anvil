from django.urls import path

from anvil.knowledge import views

urlpatterns = [
    path("knowledge/", views.knowledge_index, name="knowledge"),
    path("knowledge/upload/", views.knowledge_upload, name="knowledge_upload"),
    path("knowledge/search/", views.knowledge_search, name="knowledge_search"),
    path("knowledge/<int:pk>/delete/", views.knowledge_delete, name="knowledge_delete"),
]
