import json
import os
import sys
import time
import socket
import threading
from unittest.mock import patch

import mysql.connector
import pytest
from werkzeug.serving import make_server
from werkzeug.security import generate_password_hash
from flask.sessions import SecureCookieSessionInterface
from playwright.sync_api import Page

# Asegurar raíz del proyecto en sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from app import app
from config import Config
from models.db import ConexionBD

BASE_URL = "http://127.0.0.1:5000"
SESION_PATH = os.path.join(os.path.dirname(__file__), "sesion.json")

# Credenciales existentes en seguridad.sql
ADMIN_CEDULA = "18998754"
ADMIN_NOMBRE = "Prueba Sistema"
ADMIN_EMAIL = "prueba@gmail.com"
ADMIN_PASS = "12345678"

VENDEDOR_CEDULA = "5639599"
VENDEDOR_NOMBRE = "jeymar"
VENDEDOR_EMAIL = "jey@gmail.com"

CLIENTE_CEDULA = "29880513"
CLIENTE_NOMBRE = "daryeli"
CLIENTE_EMAIL = "darye@gmail.com"
CLIENTE_PASS = "12345678"

_TSM_MODULES = (
    "test_taller_ui",
    "test_servicios_ui",
    "test_mantenimiento_operacional_ui",
)


def _puerto_en_uso(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def obtener_conexion_negocio_test():
    return mysql.connector.connect(
        host=os.getenv("DB_TEST_HOST", Config.DB_NEGOCIO.get("host", "localhost")),
        user=os.getenv("DB_TEST_USER", Config.DB_NEGOCIO.get("user", "root")),
        password=os.getenv("DB_TEST_PASSWORD", Config.DB_NEGOCIO.get("password", "")),
        database="automall_test",
        autocommit=True,
    )


def obtener_conexion_seguridad_test():
    return mysql.connector.connect(
        host=os.getenv("DB_TEST_HOST", Config.DB_SEGURIDAD.get("host", "localhost")),
        user=os.getenv("DB_TEST_USER", Config.DB_SEGURIDAD.get("user", "root")),
        password=os.getenv("DB_TEST_PASSWORD", Config.DB_SEGURIDAD.get("password", "")),
        database="seguridad_test",
        autocommit=True,
    )


def _generar_cookie_flask(datos_sesion: dict) -> str:
    serializer = SecureCookieSessionInterface().get_signing_serializer(app)
    return serializer.dumps(datos_sesion)


def _actualizar_sesion_json():
    """Actualiza tests/interfaz/sesion.json con una cookie firmada vigente para TESTING=True."""
    cookie_val = _generar_cookie_flask(
        {
            "cedula_usuario": ADMIN_CEDULA,
            "cod_rol": 1,
            "usuario_nombre": ADMIN_NOMBRE,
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
    cedula: str = ADMIN_CEDULA,
    nombre: str = ADMIN_NOMBRE,
    cod_rol: int = 1,
    correo: str = ADMIN_EMAIL,
):
    """Inyecta una cookie de sesión Flask firmada sin depender del CAPTCHA."""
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


def inyectar_sesion_admin(target, base_url: str = BASE_URL):
    inyectar_sesion_usuario(
        target,
        base_url=base_url,
        cedula=ADMIN_CEDULA,
        nombre=ADMIN_NOMBRE,
        cod_rol=1,
        correo=ADMIN_EMAIL,
    )


def inyectar_sesion_vendedor(target, base_url: str = BASE_URL):
    inyectar_sesion_usuario(
        target,
        base_url=base_url,
        cedula=VENDEDOR_CEDULA,
        nombre=VENDEDOR_NOMBRE,
        cod_rol=3,
        correo=VENDEDOR_EMAIL,
    )


def inyectar_sesion_cliente(target, base_url: str = BASE_URL):
    inyectar_sesion_usuario(
        target,
        base_url=base_url,
        cedula=CLIENTE_CEDULA,
        nombre=CLIENTE_NOMBRE,
        cod_rol=4,
        correo=CLIENTE_EMAIL,
    )


def inyectar_captcha_cookie(target, base_url: str = BASE_URL, codigo: str = "SMOKE"):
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


def limpiar_usuario(cedula_o_db, correo_o_cedula=None):
    """Elimina un usuario creado durante una prueba UI."""
    try:
        if hasattr(cedula_o_db, "conectar"):
            conn = cedula_o_db.conectar()
            cedula = correo_o_cedula
            correo = None
        else:
            conn = ConexionBD.obtener_conexion_seguridad()
            cedula = cedula_o_db
            correo = correo_o_cedula
        cur = conn.cursor()
        if cedula:
            cur.execute("DELETE FROM t_det_repuesta WHERE cedula_usuario = %s", (cedula,))
            cur.execute("DELETE FROM t_usuario WHERE cedula_usuario = %s", (cedula,))
        if correo:
            cur.execute("DELETE FROM t_usuario WHERE correo = %s", (correo,))
        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        pass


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
def servidor_ui_global():
    """Garantiza un servidor Flask activo en http://127.0.0.1:5000 para las pruebas UI."""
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


@pytest.fixture(scope="module")
def ui_server(servidor_ui_global):
    """Prepara una cita temporal de prueba y retorna metadata para test_ui_citas."""
    conn = None
    cod_cita = None
    try:
        conn = ConexionBD.obtener_conexion_negocio() if hasattr(ConexionBD, "obtener_conexion_negocio") else ConexionBD.obtener_conexion()
        cur = conn.cursor()
        cur.execute("SELECT cod_catalogo FROM catalogo WHERE estado = 'Activo' LIMIT 1")
        row_cat = cur.fetchone()
        cod_catalogo = row_cat[0] if row_cat else 33
        cur.execute(
            """
            INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo)
            VALUES ('Pendiente', '2029-12-10', '09:30:00', %s, %s, 1)
            """,
            (cod_catalogo, CLIENTE_CEDULA),
        )
        conn.commit()
        cod_cita = cur.lastrowid
        cur.close()
    except Exception:
        pass
    finally:
        if conn:
            conn.close()

    yield {"url": servidor_ui_global, "cod_cita_ui": cod_cita}

    if cod_cita is not None:
        conn_del = None
        try:
            conn_del = ConexionBD.obtener_conexion()
            cur_del = conn_del.cursor()
            cur_del.execute("DELETE FROM citas WHERE cod_citas = %s", (cod_cita,))
            conn_del.commit()
            cur_del.close()
        except Exception:
            pass
        finally:
            if conn_del:
                conn_del.close()


@pytest.fixture(scope="session")
def base_url(servidor_ui_global):
    return servidor_ui_global


@pytest.fixture(scope="session")
def ui_base_url(servidor_ui_global):
    return servidor_ui_global


@pytest.fixture
def admin_page(page: Page, servidor_ui_global):
    inyectar_sesion_admin(page.context, servidor_ui_global)
    return page


@pytest.fixture
def login_admin(page: Page, servidor_ui_global):
    inyectar_sesion_admin(page.context, servidor_ui_global)
    return page


@pytest.fixture
def login_vendedor(page: Page, servidor_ui_global):
    inyectar_sesion_vendedor(page.context, servidor_ui_global)
    return page


@pytest.fixture
def login_cliente(page: Page, servidor_ui_global):
    inyectar_sesion_cliente(page.context, servidor_ui_global)
    return page


@pytest.fixture(autouse=True)
def asegurar_usuario_cliente_ui(request):
    """Asegura el cliente '11111112' para test_ui_clientes y mantiene TESTING=True entre pruebas."""
    app.config["TESTING"] = True
    if "test_ui_clientes" not in request.module.__name__:
        yield
        return

    conn = None
    creado = False
    try:
        conn = ConexionBD.obtener_conexion_seguridad()
        cur = conn.cursor()
        cur.execute("SELECT cedula_usuario FROM t_usuario WHERE cedula_usuario = '11111112'")
        if not cur.fetchone():
            cur.execute(
                """
                INSERT INTO t_usuario
                (cedula_usuario, nombre, apellido, telefono, direccion, correo, password,
                 estado, fecha_registro, cod_rol, foto)
                VALUES ('11111112', 'Cliente', 'UI', '04141111112', 'Direccion UI',
                        'cliente.ui@automall.com', %s, 1, CURDATE(), 4, 'default.png')
                """,
                (generate_password_hash("12345678"),),
            )
            conn.commit()
            creado = True
        cur.close()
    except Exception:
        pass
    finally:
        if conn:
            conn.close()

    yield

    if creado:
        limpiar_usuario("11111112", "cliente.ui@automall.com")


@pytest.fixture(autouse=True)
def aislar_tsm_ui(request):
    """Aísla en automall_test / seguridad_test las suites UI de taller, servicios y mantenimiento operacional."""
    mod_name = request.module.__name__
    if not any(m in mod_name for m in _TSM_MODULES):
        yield
        return

    def _limpiar():
        conn = None
        try:
            conn = obtener_conexion_negocio_test()
            cur = conn.cursor()
            cur.execute("SET FOREIGN_KEY_CHECKS = 0;")
            cur.execute("DELETE FROM mantenimiento_cant;")
            cur.execute("DELETE FROM det_mantenimiento;")
            cur.execute("DELETE FROM mantenimiento;")
            cur.execute("DELETE FROM det_servicios;")
            cur.execute("DELETE FROM servicios;")
            cur.execute("DELETE FROM taller;")
            cur.execute("UPDATE vehiculo SET estado = 'Disponible' WHERE placa = 'GH567IJ';")
            cur.execute("UPDATE vehiculo SET estado = 'Mantenimiento' WHERE placa = 'IJ678KL';")
            cur.execute("SET FOREIGN_KEY_CHECKS = 1;")
            cur.close()
        except Exception:
            pass
        finally:
            if conn:
                conn.close()

    _limpiar()
    with patch("models.db.ConexionBD.obtener_conexion", side_effect=obtener_conexion_negocio_test), \
         patch("models.db.ConexionBD.obtener_conexion_seguridad", side_effect=obtener_conexion_seguridad_test):
        yield
    _limpiar()
