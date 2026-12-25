"""Smoke-тесты инфраструктуры A01: маршрут главной и доступ к БД."""

import pytest
from django.db import connection
from django.urls import reverse


def test_home_url_reverses_to_root():
    """Имя маршрута home разрешается в корень сайта."""
    assert reverse("home") == "/"


@pytest.mark.django_db
def test_database_connection():
    """Соединение с PostgreSQL из настроек работает."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)
