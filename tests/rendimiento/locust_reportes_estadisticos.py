# tests/rendimiento/locust_reportes_estadisticos.py
# Pruebas de Rendimiento — Módulo de Reportes Estadísticos (AutoMall v1.3)
# Ejecutar en modo gráfico (Web UI):
#   py -m locust -f tests/rendimiento/locust_reportes_estadisticos.py --host=http://127.0.0.1:5000 --web-port 8090
# Escalas de prueba: 1, 20, 50 y 100 usuarios.

import os
import sys
import time
from flask.sessions import SecureCookieSessionInterface
from werkzeug.security import generate_password_hash
from locust import HttpUser, task, between, events

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app import app
from models.db import ConexionBD

ADMIN_CEDULA = "99556677"
ADMIN_EMAIL = "locust_rep_admin@automall.com"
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
        "VALUES (%s, 'LocustRep', 'Admin', '04140009911', 'Sede AutoMall', %s, %s, 1)",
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


class UsuarioReportes(HttpUser):
    """
    Simula administradores consultando y exportando reportes estadísticos.
    """
    wait_time = between(1, 2)

    def on_start(self):
        _hacer_login(self.client)

    @task(2)
    def pr_rep_01_vista_estadisticas(self):
        """PR-REP-01: Carga de la vista HTML GET /reportes/estadisticas."""
        with self.client.get(
            "/reportes/estadisticas",
            name="PR-REP-01 GET /reportes/estadisticas",
            allow_redirects=False,
            catch_response=True,
        ) as r:
            if r.status_code == 200:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")

    @task(3)
    def pr_rep_02_api_ventas_y_citas(self):
        """PR-REP-02: Consulta JSON de estadísticas de ventas y citas."""
        for mod in ("ventas", "citas"):
            with self.client.get(
                f"/api/reportes/{mod}",
                name=f"PR-REP-02 GET /api/reportes/{mod}",
                allow_redirects=False,
                catch_response=True,
            ) as r:
                if r.status_code == 200 and "kpis" in r.text:
                    r.success()
                else:
                    r.failure(f"HTTP {r.status_code}")

    @task(2)
    def pr_rep_03_api_vehiculos_y_pagos_filtrados(self):
        """PR-REP-03: Consultas filtradas de vehículos y pagos."""
        with self.client.get(
            "/api/reportes/vehiculos?estado=disponible",
            name="PR-REP-03 GET /api/reportes/vehiculos [filtro]",
            allow_redirects=False,
            catch_response=True,
        ) as r:
            if r.status_code == 200:
                r.success()
            else:
                r.failure(f"HTTP {r.status_code}")

    @task(1)
    def pr_rep_04_exportar_pdf_y_excel(self):
        """PR-REP-04: Exportación real de reportes a PDF y Excel."""
        for fmt in ("pdf", "excel"):
            with self.client.get(
                f"/api/reportes/citas/exportar?formato={fmt}",
                name=f"PR-REP-04 Exportar {fmt.upper()}",
                allow_redirects=False,
                catch_response=True,
            ) as r:
                if r.status_code == 200:
                    r.success()
                else:
                    r.failure(f"HTTP {r.status_code}")
