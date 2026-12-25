"""Корневой URLconf проекта BMW/MINI Recommender."""

from django.contrib import admin
from django.urls import include, path
from apps.recommendations.views import home

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", home, name="home"),
    path("", include("apps.accounts.urls")),
    path("", include("apps.vehicles.urls")),
    path("", include("apps.catalog.urls")),
    path("", include("apps.interactions.urls")),
    path("", include("apps.recommendations.urls")),
]
