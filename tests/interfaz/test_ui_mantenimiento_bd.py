# tests/interfaz/test_ui_mantenimiento_bd.py
import os
import sys
import time
import shutil
import tempfile
import threading
import pytest
from werkzeug.serving import make_server
from flask.sessions import SecureCookieSessionInterface
from playwright.sync_api import expect

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app import app
from utils.session_store import crear_sesion
from utils.notificaciones_manager import FILE_PATH as NOTIF_FILE_PATH


class _ServerThread(threading.Thread):
    def __init__(self, flask_app, host="127.0.0.1", port=5070):
        super().__init__(daemon=True)
        self.server = make_server(host, port, flask_app)
        self.ctx = flask_app.app_context()
        self.ctx.push()

    def run(self):
        self.server.serve_forever()

    def shutdown(self):
        self.server.shutdown()


@pytest.fixture(scope="module")
def ui_mant_server():
    backup_path = f"{NOTIF_FILE_PATH}.bak_ui_mant"
    existia = os.path.exists(NOTIF_FILE_PATH)
    if existia:
        shutil.copy2(NOTIF_FILE_PATH, backup_path)

    prev_testing = app.config.get("TESTING", False)
    app.config["TESTING"] = False
    srv = _ServerThread(app, host="127.0.0.1", port=5070)
    srv.start()
    time.sleep(0.5)
    yield "http://127.0.0.1:5070"
    srv.shutdown()
    app.config["TESTING"] = prev_testing

    if existia and os.path.exists(backup_path):
        shutil.move(backup_path, NOTIF_FILE_PATH)
    elif not existia and os.path.exists(NOTIF_FILE_PATH):
        os.remove(NOTIF_FILE_PATH)


def _inyectar_sesion(context, base_url, cedula="14094670", nombre="yesenia", cod_rol=1):
    si = SecureCookieSessionInterface()
    serializer = si.get_signing_serializer(app)
    cookie_val = serializer.dumps({
        "cedula_usuario": cedula,
        "usuario_nombre": nombre,
        "cod_rol": cod_rol,
        "session_token": crear_sesion(cedula),
    })
    context.add_cookies([{"name": "session", "value": cookie_val, "url": base_url}])


class TestUIMantenimientoBD:
    def test_ci_mant_01_sin_sesion_redirige_login(self, page, ui_mant_server):
        """CI-MANT-01: Navegar a /mantenimiento sin sesión redirige a /login."""
        page.goto(f"{ui_mant_server}/mantenimiento")
        page.wait_for_url("**/login**", timeout=5000)
        assert "/login" in page.url

    def test_ci_mant_02_rol_cliente_redirige_inicio(self, page, ui_mant_server):
        """CI-MANT-02: Navegar a /mantenimiento como cliente redirige al inicio (/)."""
        _inyectar_sesion(page.context, ui_mant_server, cedula="29880513", nombre="daryeli", cod_rol=4)
        page.goto(f"{ui_mant_server}/mantenimiento")
        page.wait_for_url(f"{ui_mant_server}/", timeout=5000)
        assert page.url.rstrip("/") == ui_mant_server.rstrip("/")

    def test_ci_mant_03_renderizado_tarjetas_automall_y_seguridad(self, page, ui_mant_server):
        """CI-MANT-03: Como admin, /mantenimiento muestra tarjetas automall y seguridad con inputs y botones."""
        _inyectar_sesion(page.context, ui_mant_server)
        page.goto(f"{ui_mant_server}/mantenimiento")

        expect(page.locator("h2")).to_contain_text("Mantenimiento del Sistema")
        expect(page.locator("text=Base de Datos: automall")).to_be_visible()
        expect(page.locator("text=Base de Datos: seguridad")).to_be_visible()
        expect(page.locator("#file-automall")).to_be_visible()
        expect(page.locator("#file-seguridad")).to_be_visible()

    def test_ci_mant_04_importar_sin_archivo_muestra_alerta_warning(self, page, ui_mant_server):
        """CI-MANT-04: Pulsar importar sin seleccionar archivo muestra alerta warning en #alert-container."""
        _inyectar_sesion(page.context, ui_mant_server)
        page.goto(f"{ui_mant_server}/mantenimiento")

        page.locator("button:has-text('Ejecutar Importacion de la Base de Datos')").first.click()
        alerta = page.locator("#alert-container .alert-warning")
        expect(alerta).to_be_visible(timeout=5000)
        expect(alerta).to_contain_text("selecciona primero un archivo .sql")

    def test_ci_mant_05_exportar_backup_automall_muestra_alerta_y_descarga(self, page, ui_mant_server):
        """CI-MANT-05: Pulsar 'Exportar en la PC' en automall muestra alerta info y descarga backup_automall.sql."""
        _inyectar_sesion(page.context, ui_mant_server)
        page.goto(f"{ui_mant_server}/mantenimiento")

        with page.expect_download(timeout=15000) as dl_info:
            page.locator("button:has-text('Exportar en la PC')").first.click()
        dl = dl_info.value
        assert dl.suggested_filename == "backup_automall.sql"
        expect(page.locator("#alert-container .alert-info")).to_be_visible()

    def test_ci_mant_06_importar_sql_inocuo_con_confirmacion_muestra_exito(self, page, ui_mant_server):
        """CI-MANT-06: Seleccionar archivo .sql inocuo y aceptar diálogo confirm() muestra alerta de éxito."""
        _inyectar_sesion(page.context, ui_mant_server)
        page.goto(f"{ui_mant_server}/mantenimiento")

        tmp_sql = os.path.join(tempfile.gettempdir(), "ui_restore_inocuo.sql")
        with open(tmp_sql, "w", encoding="utf-8") as f:
            f.write("-- UI test inocuo\nSELECT 1;\n")

        try:
            page.set_input_files("#file-automall", tmp_sql)
            page.once("dialog", lambda d: d.accept())
            page.locator("button:has-text('Ejecutar Importacion de la Base de Datos')").first.click()

            alerta = page.locator("#alert-container .alert-success")
            expect(alerta).to_be_visible(timeout=10000)
            expect(alerta).to_contain_text("restaurada exitosamente")
        finally:
            if os.path.exists(tmp_sql):
                os.remove(tmp_sql)

    def test_ci_mant_07_importar_archivo_no_sql_muestra_alerta_sin_confirm(self, page, ui_mant_server):
        """
        CI-MANT-07 [DEFECTO CICLO 1]: Al seleccionar un archivo que no termina en .sql (ej. .txt),
        mantenimiento.js debería validar la extensión en cliente y mostrar alerta sin abrir confirm().
        """
        _inyectar_sesion(page.context, ui_mant_server)
        page.goto(f"{ui_mant_server}/mantenimiento")

        tmp_txt = os.path.join(tempfile.gettempdir(), "ui_invalido.txt")
        with open(tmp_txt, "w", encoding="utf-8") as f:
            f.write("archivo invalido")

        dialog_abierto = []
        page.on("dialog", lambda d: (dialog_abierto.append(d.message), d.dismiss()))

        try:
            page.set_input_files("#file-automall", tmp_txt)
            page.locator("button:has-text('Ejecutar Importacion de la Base de Datos')").first.click()
            page.wait_for_timeout(300)
            assert len(dialog_abierto) == 0, f"Se abrió confirm() indebidamente: {dialog_abierto}"
            expect(page.locator("#alert-container .alert-warning, #alert-container .alert-danger")).to_be_visible()
        finally:
            if os.path.exists(tmp_txt):
                os.remove(tmp_txt)
