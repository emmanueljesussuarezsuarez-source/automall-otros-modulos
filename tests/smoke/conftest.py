import os
import mysql.connector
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


def _credenciales_smoke(database: str) -> dict:
    host = os.getenv("DB_TEST_HOST", os.getenv("DB_HOST", Config.DB_NEGOCIO.get("host", "localhost")))
    user = os.getenv("DB_TEST_USER", os.getenv("DB_USER", Config.DB_NEGOCIO.get("user", "root")))
    password = os.getenv("DB_TEST_PASSWORD", os.getenv("DB_PASSWORD", Config.DB_NEGOCIO.get("password", "")))
    return {
        "host": host,
        "user": user,
        "password": password,
        "database": database,
    }


def _conectar_negocio_test(cls=None):
    return mysql.connector.connect(**_credenciales_smoke("automall_test"))


def _conectar_seguridad_test(cls=None):
    return mysql.connector.connect(**_credenciales_smoke("seguridad_test"))


def aplicar_entorno_testing_bd(monkeypatch):
    """Fuerza ConexionBD y Config hacia automall_test / seguridad_test sin recrear pools."""
    monkeypatch.setenv("FLASK_ENV", "testing")
    creds_neg = _credenciales_smoke("automall_test")
    creds_seg = _credenciales_smoke("seguridad_test")

    for clave, valor in creds_neg.items():
        monkeypatch.setitem(Config.DB_NEGOCIO, clave, valor)
    for clave, valor in creds_seg.items():
        monkeypatch.setitem(Config.DB_SEGURIDAD, clave, valor)

    monkeypatch.setattr(ConexionBD, "obtener_conexion", classmethod(_conectar_negocio_test))
    monkeypatch.setattr(ConexionBD, "obtener_conexion_seguridad", classmethod(_conectar_seguridad_test))
