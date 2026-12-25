from django.apps import AppConfig


class RecommendationsConfig(AppConfig):
    """Интеграция ML и выдача рекомендаций."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.recommendations"
    verbose_name = "Рекомендации"
