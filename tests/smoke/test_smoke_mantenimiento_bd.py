# tests/smoke/test_smoke_mantenimiento_bd.py
# Pruebas de Humo — Módulo de Mantenimiento de Base de Datos
import io
import os
import sys
import shutil
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app import app
from utils.notificaciones_manager import FILE_PATH as NOTIF_FILE_PATH


@pytest.fixture(autouse=True)
def respaldar_notificaciones_smoke():
    backup_path = f"{NOTIF_FILE_PATH}.bak_smoke_mant"
    existia = os.path.exists(NOTIF_FILE_PATH)
    if existia:
        shutil.copy2(NOTIF_FILE_PATH, backup_path)
    yield
    if existia and os.path.exists(backup_path):
        shutil.move(backup_path, NOTIF_FILE_PATH)
    elif not existia and os.path.exists(NOTIF_FILE_PATH):
        os.remove(NOTIF_FILE_PATH)


@pytest.fixture
def cliente():
    app.config["TESTING"] = True
    app.secret_key = "test_secret_smoke_mant"
    with app.test_client() as c:
        yield c


def _set_sesion(c, cedula="14094670", nombre="yesenia", rol=1):
    with c.session_transaction() as sess:
        sess["cedula_usuario"] = cedula
        sess["usuario_nombre"] = nombre
        sess["cod_rol"] = rol


class TestSmokeMantenimientoBD:
    def test_cs_mant_01_vista_sin_sesion_redirige(self, cliente):
        """CS-MANT-01: GET /mantenimiento sin sesión redirige a /login."""
        resp = cliente.get("/mantenimiento", follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.location

    def test_cs_mant_02_rol_cliente_bloqueado(self, cliente):
        """CS-MANT-02: Rol cliente (cod_rol=4) es bloqueado en vista, respaldo y restauración."""
        _set_sesion(cliente, cedula="11111112", nombre="Cliente", rol=4)
        assert cliente.get("/mantenimiento", follow_redirects=False).status_code == 302
        assert cliente.get("/api/backup/automall").status_code == 403
        assert cliente.post("/api/restore/automall", data={}).status_code == 403

    def test_cs_mant_03_vista_principal_responde_200(self, cliente):
        """CS-MANT-03: GET /mantenimiento carga correctamente para administrador."""
        _set_sesion(cliente, rol=1)
        resp = cliente.get("/mantenimiento")
        assert resp.status_code == 200
        assert b"html" in resp.data.lower()

    def test_cs_mant_04_respaldo_bd_invalida_retorna_400(self, cliente):
        """CS-MANT-04: GET /api/backup/otra_bd retorna HTTP 400."""
        _set_sesion(cliente, rol=1)
        resp = cliente.get("/api/backup/otra_bd")
        assert resp.status_code == 400

    def test_cs_mant_05_respaldo_seguridad_y_automall_operativos(self, cliente):
        """CS-MANT-05: Respaldo de 'seguridad' y 'automall' responden HTTP 200 con volcado SQL."""
        _set_sesion(cliente, rol=1)
        for db in ("seguridad", "automall"):
            resp = cliente.get(f"/api/backup/{db}")
            try:
                assert resp.status_code == 200
                assert b"CREATE TABLE" in resp.data or b"MySQL dump" in resp.data or b"MariaDB dump" in resp.data
            finally:
                resp.close()

    def test_cs_mant_06_restaurar_validaciones_basicas(self, cliente):
        """CS-MANT-06: POST /api/restore/automall rechaza petición sin archivo, .txt y archivo vacío."""
        _set_sesion(cliente, rol=1)
        assert cliente.post("/api/restore/automall", data={}).status_code == 400

        resp_txt = cliente.post(
            "/api/restore/automall",
            data={"backup_file": (io.BytesIO(b"SELECT 1;"), "malo.txt")},
            content_type="multipart/form-data",
        )
        assert resp_txt.status_code == 400

        resp_vacio = cliente.post(
            "/api/restore/automall",
            data={"backup_file": (io.BytesIO(b""), "vacio.sql")},
            content_type="multipart/form-data",
        )
        assert resp_vacio.status_code == 400

    def test_cs_mant_07_restaurar_sql_inocuo_operativo(self, cliente):
        """CS-MANT-07: POST /api/restore/automall con SQL inocuo responde HTTP 200."""
        _set_sesion(cliente, rol=1)
        resp = cliente.post(
            "/api/restore/automall",
            data={"backup_file": (io.BytesIO(b"-- smoke test\nSELECT 1;\n"), "smoke.sql")},
            content_type="multipart/form-data",
        )
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "success"

    def test_cs_mant_08_restaurar_sql_solo_espacios_deberia_retornar_400(self, cliente):
        """
        CS-MANT-08 [DEFECTO CICLO 1]: POST /api/restore/automall con archivo .sql de solo espacios/saltos
        de línea debería retornar HTTP 400, pero actualmente solo valida os.path.getsize == 0 y retorna 200.
        """
        _set_sesion(cliente, rol=1)
        resp = cliente.post(
            "/api/restore/automall",
            data={"backup_file": (io.BytesIO(b"   \n   \t  "), "espacios.sql")},
            content_type="multipart/form-data",
        )
        assert resp.status_code == 400
