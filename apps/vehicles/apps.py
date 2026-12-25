from django.apps import AppConfig


class VehiclesConfig(AppConfig):
    """Модели автомобилей, гараж и VIN."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.vehicles"
    verbose_name = "Автомобили"
