# tests/interfaz/test_ui_reportes_estadisticos.py
import os
import sys
import time
import shutil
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
    def __init__(self, flask_app, host="127.0.0.1", port=5059):
        super().__init__(daemon=True)
        self.server = make_server(host, port, flask_app)
        self.ctx = flask_app.app_context()
        self.ctx.push()

    def run(self):
        self.server.serve_forever()

    def shutdown(self):
        self.server.shutdown()


@pytest.fixture(scope="module")
def ui_rep_server():
    backup_path = f"{NOTIF_FILE_PATH}.bak_ui_rep"
    existia = os.path.exists(NOTIF_FILE_PATH)
    if existia:
        shutil.copy2(NOTIF_FILE_PATH, backup_path)

    prev_testing = app.config.get("TESTING", False)
    app.config["TESTING"] = False
    srv = _ServerThread(app, host="127.0.0.1", port=5059)
    srv.start()
    time.sleep(0.5)
    yield "http://127.0.0.1:5059"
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


class TestUIReportesEstadisticos:
    def test_ci_rep_01_sin_sesion_redirige_login(self, page, ui_rep_server):
        """CI-REP-01: Navegar a /reportes/estadisticas sin sesión redirige a /login."""
        page.goto(f"{ui_rep_server}/reportes/estadisticas")
        page.wait_for_url("**/login**", timeout=5000)
        assert "/login" in page.url

    def test_ci_rep_02_rol_cliente_redirige_inicio(self, page, ui_rep_server):
        """CI-REP-02: Navegar a /reportes/estadisticas como cliente redirige al inicio (/)."""
        _inyectar_sesion(page.context, ui_rep_server, cedula="29880513", nombre="daryeli", cod_rol=4)
        page.goto(f"{ui_rep_server}/reportes/estadisticas")
        page.wait_for_url(f"{ui_rep_server}/", timeout=5000)
        assert page.url.rstrip("/") == ui_rep_server.rstrip("/")

    def test_ci_rep_03_carga_inicial_panel_estadisticas(self, page, ui_rep_server):
        """CI-REP-03: Como admin, /reportes/estadisticas muestra selector, botón generar, exportar y filtros."""
        _inyectar_sesion(page.context, ui_rep_server)
        page.goto(f"{ui_rep_server}/reportes/estadisticas")
        expect(page.locator("#titulo-reporte")).to_contain_text("Panel de Estadísticas")
        expect(page.locator("#selector-reporte")).to_be_visible()
        expect(page.locator("#btn-generar")).to_be_visible()
        expect(page.locator("button:has-text('Exportar')")).to_be_visible()
        expect(page.locator("#filtros-container")).to_be_visible()

    def test_ci_rep_04_cambio_modulo_actualiza_filtros_dinamicos(self, page, ui_rep_server):
        """CI-REP-04: Cambiar #selector-reporte actualiza los filtros renderizados en #filtros-container."""
        _inyectar_sesion(page.context, ui_rep_server)
        page.goto(f"{ui_rep_server}/reportes/estadisticas")

        page.select_option("#selector-reporte", value="vehiculos")
        expect(page.locator("#filtros-container")).to_contain_text("Kilometraje")

        page.select_option("#selector-reporte", value="citas")
        expect(page.locator("#filtros-container")).to_contain_text("Fecha")

    def test_ci_rep_05_generar_reporte_renderiza_kpis_graficos_y_tabla(self, page, ui_rep_server):
        """CI-REP-05: Pulsar #btn-generar renderiza KPIs, gráficos y #tabla-detalle-container."""
        _inyectar_sesion(page.context, ui_rep_server)
        page.goto(f"{ui_rep_server}/reportes/estadisticas")
        page.select_option("#selector-reporte", value="citas")
        page.click("#btn-generar")

        expect(page.locator("#kpi-container .card").first).to_be_visible(timeout=8000)
        expect(page.locator("#charts-container .card").first).to_be_visible(timeout=8000)
        expect(page.locator("#tabla-detalle-container")).to_be_visible(timeout=8000)

    def test_ci_rep_06_exportar_pdf_desde_dropdown(self, page, ui_rep_server):
        """CI-REP-06: Abrir menú Exportar y pulsar PDF dispara petición hacia /api/reportes/.../exportar?formato=pdf."""
        _inyectar_sesion(page.context, ui_rep_server)
        page.goto(f"{ui_rep_server}/reportes/estadisticas")

        page.click("button:has-text('Exportar')")
        btn_pdf = page.locator("a.exportar-opcion[data-formato='pdf']")
        expect(btn_pdf).to_be_visible()

        with page.expect_download(timeout=10000) as dl_info:
            btn_pdf.click()
        dl = dl_info.value
        assert dl.suggested_filename == "reporte_ventas.pdf"

    def test_ci_rep_07_exportar_con_fechas_invertidas_deberia_alertar_en_ui(self, page, ui_rep_server):
        """
        CI-REP-07 [DEFECTO CICLO 1]: Al intentar exportar PDF con fecha_desde > fecha_hasta,
        reportes_estadisticos.js debería validar el rango en cliente y mostrar una alerta en la UI
        en lugar de abrir una pestaña nueva con JSON crudo de error 400.
        """
        _inyectar_sesion(page.context, ui_rep_server)
        page.goto(f"{ui_rep_server}/reportes/estadisticas")
        page.select_option("#selector-reporte", value="ventas")
        page.fill("#filtros-container input[name='fecha_desde']", "2026-12-31")
        page.fill("#filtros-container input[name='fecha_hasta']", "2026-01-01")

        popups = []
        page.on("popup", lambda p: popups.append(p))
        page.click("button:has-text('Exportar')")
        page.locator("a.exportar-opcion[data-formato='pdf']").click()
        page.wait_for_timeout(500)

        assert len(popups) == 0, "Se abrió una ventana emergente con error JSON crudo en lugar de alertar en UI"
        expect(page.locator("#kpi-container .alert-danger")).to_be_visible()
