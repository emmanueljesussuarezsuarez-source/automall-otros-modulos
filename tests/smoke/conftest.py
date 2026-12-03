import os
import pytest

from app import app as flask_app
from config import Config
from models.db import ConexionBD


@pytest.fixture
def client():
    """Cliente Flask configurado en modo TESTING para las pruebas de humo."""
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False
    with flask_app.test_client() as c:
        yield c


def aplicar_entorno_testing_bd(monkeypatch):
    """Fuerza Config.DB_NEGOCIO y Config.DB_SEGURIDAD hacia automall_test / seguridad_test."""
    monkeypatch.setenv("FLASK_ENV", "testing")
    host = os.getenv("DB_TEST_HOST", os.getenv("DB_HOST", Config.DB_NEGOCIO.get("host", "localhost")))
    user = os.getenv("DB_TEST_USER", os.getenv("DB_USER", Config.DB_NEGOCIO.get("user", "root")))
    password = os.getenv("DB_TEST_PASSWORD", os.getenv("DB_PASSWORD", Config.DB_NEGOCIO.get("password", "")))

    monkeypatch.setitem(Config.DB_NEGOCIO, "host", host)
    monkeypatch.setitem(Config.DB_NEGOCIO, "user", user)
    monkeypatch.setitem(Config.DB_NEGOCIO, "password", password)
    monkeypatch.setitem(Config.DB_NEGOCIO, "database", "automall_test")

    monkeypatch.setitem(Config.DB_SEGURIDAD, "host", host)
    monkeypatch.setitem(Config.DB_SEGURIDAD, "user", user)
    monkeypatch.setitem(Config.DB_SEGURIDAD, "password", password)
    monkeypatch.setitem(Config.DB_SEGURIDAD, "database", "seguridad_test")

    # Reiniciar pools para que tomen las bases de datos de prueba
    monkeypatch.setattr(ConexionBD, "_pool_negocio", None)
    monkeypatch.setattr(ConexionBD, "_pool_seguridad", None)
