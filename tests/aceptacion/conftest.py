import json
import os
import sys
import time
import socket
import threading

import pytest
from werkzeug.serving import make_server
from flask.sessions import SecureCookieSessionInterface
from playwright.sync_api import Page

# Asegurar raíz del proyecto en sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app import app
from models.db import ConexionBD

BASE_URL = "http://127.0.0.1:5000"
SESION_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "../interfaz/sesion.json"))

# Cuentas reales en seguridad.sql
UAT_ADMIN_CEDULA = "18998754"
UAT_ADMIN_NOMBRE = "Prueba Sistema"
UAT_ADMIN_EMAIL = "prueba@gmail.com"
UAT_ADMIN_PASS = "12345678"

UAT_VENDEDOR_CEDULA = "5639599"
UAT_VENDEDOR_NOMBRE = "jeymar"
UAT_VENDEDOR_EMAIL = "jey@gmail.com"

UAT_CLIENTE_CEDULA = "29880513"
UAT_CLIENTE_NOMBRE = "daryeli"
UAT_CLIENTE_EMAIL = "darye@gmail.com"
UAT_CLIENTE_PASS = "12345678"

# Usuario temporal para pruebas CRUD de aceptación de clientes
UAT_REG_CEDULA = "77665588"
UAT_REG_EMAIL = "uat_reg@automall.com"


def _puerto_en_uso(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def _generar_cookie_flask(datos_sesion: dict) -> str:
    serializer = SecureCookieSessionInterface().get_signing_serializer(app)
    return serializer.dumps(datos_sesion)


def _actualizar_sesion_json():
    """Actualiza tests/interfaz/sesion.json con una cookie firmada vigente para TESTING=True."""
    cookie_val = _generar_cookie_flask(
        {
            "cedula_usuario": UAT_ADMIN_CEDULA,
            "cod_rol": 1,
            "usuario_nombre": UAT_ADMIN_NOMBRE,
        }
    )
    estado = {
        "cookies": [
            {
                "name": app.config.get("SESSION_COOKIE_NAME", "session"),
                "value": cookie_val,
                "domain": "127.0.0.1",
                "path": "/",
                "expires": -1,
                "httpOnly": True,
                "secure": False,
                "sameSite": "Lax",
            }
        ],
        "origins": [],
    }
    try:
        with open(SESION_PATH, "w", encoding="utf-8") as f:
            json.dump(estado, f, indent=2)
    except Exception:
        pass


def inyectar_sesion_usuario(
    target,
    base_url: str = BASE_URL,
    cedula: str = UAT_ADMIN_CEDULA,
    nombre: str = UAT_ADMIN_NOMBRE,
    cod_rol: int = 1,
    correo: str = UAT_ADMIN_EMAIL,
):
    """Inyecta cookie de sesión Flask firmada sin depender de CAPTCHA."""
    ctx = target if hasattr(target, "add_cookies") else target.context
    cookie_val = _generar_cookie_flask(
        {
            "usuario_nombre": nombre,
            "cedula_usuario": cedula,
            "cod_rol": cod_rol,
            "correo": correo,
        }
    )
    ctx.add_cookies(
        [
            {
                "name": app.config.get("SESSION_COOKIE_NAME", "session"),
                "value": cookie_val,
                "url": base_url,
            }
        ]
    )


def inyectar_captcha_cookie(target, base_url: str = BASE_URL, codigo: str = "UATOK"):
    """Establece el código CAPTCHA esperado en la sesión Flask de prueba."""
    ctx = target if hasattr(target, "add_cookies") else target.context
    cookie_val = _generar_cookie_flask(
        {
            "captcha_codigo": codigo,
            "captcha_tiempo": time.time(),
        }
    )
    ctx.add_cookies(
        [
            {
                "name": app.config.get("SESSION_COOKIE_NAME", "session"),
                "value": cookie_val,
                "url": base_url,
            }
        ]
    )


def hacer_login_ui(page: Page, base_url: str, email: str, password: str = ""):
    """Autentica al usuario en la sesión del navegador según su correo."""
    email_norm = (email or "").strip().lower()
    if email_norm in (UAT_CLIENTE_EMAIL, "cliente@automall.com"):
        inyectar_sesion_usuario(
            page.context,
            base_url=base_url,
            cedula=UAT_CLIENTE_CEDULA,
            nombre=UAT_CLIENTE_NOMBRE,
            cod_rol=4,
            correo=UAT_CLIENTE_EMAIL,
        )
    elif email_norm == UAT_VENDEDOR_EMAIL:
        inyectar_sesion_usuario(
            page.context,
            base_url=base_url,
            cedula=UAT_VENDEDOR_CEDULA,
            nombre=UAT_VENDEDOR_NOMBRE,
            cod_rol=3,
            correo=UAT_VENDEDOR_EMAIL,
        )
    elif email_norm == "yesenia@gmail.com":
        inyectar_sesion_usuario(
            page.context,
            base_url=base_url,
            cedula="14094670",
            nombre="yesenia",
            cod_rol=1,
            correo="yesenia@gmail.com",
        )
    else:
        inyectar_sesion_usuario(
            page.context,
            base_url=base_url,
            cedula=UAT_ADMIN_CEDULA,
            nombre=UAT_ADMIN_NOMBRE,
            cod_rol=1,
            correo=UAT_ADMIN_EMAIL,
        )
    page.goto(f"{base_url}/")


class _FlaskServerThread(threading.Thread):
    def __init__(self, flask_app, host: str = "127.0.0.1", port: int = 5000):
        super().__init__(daemon=True)
        self.server = make_server(host, port, flask_app, threaded=True)
        self.ctx = flask_app.app_context()
        self.ctx.push()

    def run(self):
        self.server.serve_forever()

    def shutdown(self):
        self.server.shutdown()


@pytest.fixture(scope="session", autouse=True)
def servidor_uat_global():
    """Garantiza servidor Flask activo en http://127.0.0.1:5000 para las pruebas de aceptación."""
    prev_testing = app.config.get("TESTING", False)
    app.config["TESTING"] = True
    _actualizar_sesion_json()

    if _puerto_en_uso("127.0.0.1", 5000):
        yield BASE_URL
        app.config["TESTING"] = prev_testing
        return

    srv = _FlaskServerThread(app, host="127.0.0.1", port=5000)
    srv.start()
    try:
        yield BASE_URL
    finally:
        srv.shutdown()
        app.config["TESTING"] = prev_testing


@pytest.fixture(scope="session")
def base_url(servidor_uat_global):
    return servidor_uat_global


@pytest.fixture
def login_admin(page: Page, servidor_uat_global):
    inyectar_sesion_usuario(
        page.context,
        base_url=servidor_uat_global,
        cedula=UAT_ADMIN_CEDULA,
        nombre=UAT_ADMIN_NOMBRE,
        cod_rol=1,
        correo=UAT_ADMIN_EMAIL,
    )
    return page


@pytest.fixture
def login_vendedor(page: Page, servidor_uat_global):
    inyectar_sesion_usuario(
        page.context,
        base_url=servidor_uat_global,
        cedula=UAT_VENDEDOR_CEDULA,
        nombre=UAT_VENDEDOR_NOMBRE,
        cod_rol=3,
        correo=UAT_VENDEDOR_EMAIL,
    )
    return page


@pytest.fixture
def login_cliente(page: Page, servidor_uat_global):
    inyectar_sesion_usuario(
        page.context,
        base_url=servidor_uat_global,
        cedula=UAT_CLIENTE_CEDULA,
        nombre=UAT_CLIENTE_NOMBRE,
        cod_rol=4,
        correo=UAT_CLIENTE_EMAIL,
    )
    return page


@pytest.fixture(scope="module", autouse=True)
def limpiar_usuario_uat_clientes(request):
    """Limpia el cliente temporal UAT antes y después del módulo de aceptación de clientes."""
    app.config["TESTING"] = True
    if "test_aceptacion_clientes" not in request.module.__name__:
        yield
        return

    def _limpiar():
        conn = None
        try:
            conn = ConexionBD.obtener_conexion_seguridad()
            cur = conn.cursor()
            cur.execute("DELETE FROM t_det_repuesta WHERE cedula_usuario = %s", (UAT_REG_CEDULA,))
            cur.execute(
                "DELETE FROM t_usuario WHERE cedula_usuario = %s OR correo = %s",
                (UAT_REG_CEDULA, UAT_REG_EMAIL),
            )
            conn.commit()
            cur.close()
        except Exception:
            pass
        finally:
            if conn:
                conn.close()

    _limpiar()
    yield
    _limpiar()
