from django.apps import AppConfig


class CatalogConfig(AppConfig):
    """Технический каталог функций, правила совместимости и импорт."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.catalog"
    verbose_name = "Каталог"
