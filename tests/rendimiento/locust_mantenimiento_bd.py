# tests/rendimiento/locust_mantenimiento_bd.py
# Pruebas de Rendimiento — Módulo de Mantenimiento de Base de Datos (AutoMall v1.3)
# Ejecutar en modo gráfico (Web UI):
#   py -m locust -f tests/rendimiento/locust_mantenimiento_bd.py --host=http://127.0.0.1:5000 --web-port 8090
# Escalas de prueba: 1, 20, 50 y 100 usuarios.

import io
import os
import sys
import time
from flask.sessions import SecureCookieSessionInterface
from werkzeug.security import generate_password_hash
from locust import HttpUser, task, between, events

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app import app
from models.db import ConexionBD

ADMIN_CEDULA = "99556688"
ADMIN_EMAIL = "locust_mant_admin@automall.com"
ADMIN_PASS = "LocustPerf1*"
CAPTCHA_CODE = "ABCD"


def _crear_cookie_firmada(data: dict) -> str:
    si = SecureCookieSessionInterface()
    serializer = si.get_signing_serializer(app)
    return serializer.dumps(data)


def _limpiar_admin():
    conn = ConexionBD.obtener_conexion_seguridad()
    cur = conn.cursor()
    cur.execute("DELETE FROM t_bitacora WHERE cedula_usuario = %s", (ADMIN_CEDULA,))
    cur.execute("DELETE FROM t_det_repuesta WHERE cedula_usuario = %s", (ADMIN_CEDULA,))
    cur.execute("DELETE FROM t_usuario WHERE cedula_usuario = %s OR correo = %s", (ADMIN_CEDULA, ADMIN_EMAIL))
    conn.commit()
    cur.close()
    conn.close()


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    _limpiar_admin()
    conn = ConexionBD.obtener_conexion_seguridad()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO t_usuario (cedula_usuario, nombre, apellido, telefono, direccion, correo, password, cod_rol) "
        "VALUES (%s, 'LocustMant', 'Admin', '04140009922', 'Sede AutoMall', %s, %s, 1)",
        (ADMIN_CEDULA, ADMIN_EMAIL, generate_password_hash(ADMIN_PASS)),
    )
    conn.commit()
    cur.close()
    conn.close()


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    try:
        _limpiar_admin()
    except Exception:
        pass


def _hacer_login(client):
    client.cookies.clear()
    cookie_captcha = _crear_cookie_firmada({
        "captcha_codigo": CAPTCHA_CODE,
        "captcha_tiempo": time.time() + 86400,
    })
    with client.post(
        "/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASS, "captcha": CAPTCHA_CODE},
        cookies={"session": cookie_captcha},
        headers={"Content-Type": "application/json"},
        name="POST /login [auth]",
        catch_response=True,
    ) as r:
        try:
            if r.json().get("status") == "success":
                r.success()
                return True
            r.failure("Login fallido")
            return False
        except Exception as e:
            r.failure(f"Error login: {e}")
            return False


class UsuarioMantenimiento(HttpUser):
    """
    Simula administradores ejecutando vista, respaldos y restauraciones inocuas en Mantenimiento BD.
    """
    wait_time = between(1, 2)

    def on_start(self):
        _hacer_login(self.client)

    @task(3)
    def pr_mant_01_vista_mantenimiento(self):
        """PR-MANT-01: Carga de la vista HTML GET /mantenimiento."""
        with self.client.get(
            "/mantenimiento",
            name="PR-MANT-01 GET /mantenimiento",
            allow_redirects=False,
            catch_response=True,
        ) as r:
            if r.status_code == 200:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")

    @task(2)
    def pr_mant_02_backup_seguridad(self):
        """PR-MANT-02: Respaldo SQL de 'seguridad' mediante mysqldump."""
        with self.client.get(
            "/api/backup/seguridad",
            name="PR-MANT-02 GET /api/backup/seguridad",
            allow_redirects=False,
            catch_response=True,
        ) as r:
            if r.status_code == 200:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")

    @task(2)
    def pr_mant_03_backup_automall(self):
        """PR-MANT-03: Respaldo SQL de 'automall' mediante mysqldump."""
        with self.client.get(
            "/api/backup/automall",
            name="PR-MANT-03 GET /api/backup/automall",
            allow_redirects=False,
            catch_response=True,
        ) as r:
            if r.status_code == 200:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")

    @task(1)
    def pr_mant_04_restore_inocuo(self):
        """PR-MANT-04: Restauración SQL inocua ('SELECT 1;') contra mysql."""
        sql_inocuo = io.BytesIO(b"-- Locust perf inocuo\nSELECT 1;\n")
        with self.client.post(
            "/api/restore/automall",
            files={"backup_file": ("locust_inocuo.sql", sql_inocuo, "application/sql")},
            name="PR-MANT-04 POST /api/restore/automall",
            allow_redirects=False,
            catch_response=True,
        ) as r:
            if r.status_code == 200:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}: {r.text[:120]}")
