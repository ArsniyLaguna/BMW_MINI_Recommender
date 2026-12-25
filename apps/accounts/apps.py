from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Аккаунты, вход, профиль интересов."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    verbose_name = "Аккаунты"
