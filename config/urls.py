"""Корневой URLconf проекта BMW/MINI Recommender."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", TemplateView.as_view(template_name="home.html"), name="home"),
    path("", include("apps.accounts.urls")),
    path("", include("apps.vehicles.urls")),
    path("", include("apps.catalog.urls")),
    path("", include("apps.interactions.urls")),
    path("", include("apps.recommendations.urls")),
]
