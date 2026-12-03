# tests/smoke/test_smoke_reportes_estadisticos.py
# Pruebas de Humo — Módulo de Reportes Estadísticos
import os
import sys
import shutil
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app import app
from utils.notificaciones_manager import FILE_PATH as NOTIF_FILE_PATH


@pytest.fixture(autouse=True)
def respaldar_notificaciones_smoke():
    backup_path = f"{NOTIF_FILE_PATH}.bak_smoke_rep"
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
    app.secret_key = "test_secret_smoke_rep"
    with app.test_client() as c:
        yield c


def _set_sesion(c, cedula="14094670", nombre="yesenia", rol=1):
    with c.session_transaction() as sess:
        sess["cedula_usuario"] = cedula
        sess["usuario_nombre"] = nombre
        sess["cod_rol"] = rol


class TestSmokeReportesEstadisticos:
    def test_cs_rep_01_vista_sin_sesion_redirige(self, cliente):
        """CS-REP-01: GET /reportes/estadisticas sin sesión redirige a /login."""
        resp = cliente.get("/reportes/estadisticas", follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.location

    def test_cs_rep_02_rol_cliente_bloqueado(self, cliente):
        """CS-REP-02: Rol cliente (cod_rol=4) es bloqueado en vista y API de reportes."""
        _set_sesion(cliente, cedula="11111112", nombre="Cliente", rol=4)
        assert cliente.get("/reportes/estadisticas", follow_redirects=False).status_code == 302
        assert cliente.get("/api/reportes/ventas").status_code == 403

    def test_cs_rep_03_vista_principal_responde_200(self, cliente):
        """CS-REP-03: GET /reportes/estadisticas carga correctamente para administrador."""
        _set_sesion(cliente, rol=1)
        resp = cliente.get("/reportes/estadisticas")
        assert resp.status_code == 200
        assert b"html" in resp.data.lower()

    @pytest.mark.parametrize(
        "url",
        [
            "/api/reportes/ventas?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&tipo_venta=contado&estado=pagada&min_precio=0&max_precio=999999&con_poder=1&con_traspaso=0&placa=NONE999&cedula_usuario=11111112",
            "/api/reportes/ventas?con_poder=0&con_traspaso=1",
            "/api/reportes/vehiculos?placa=NONE999&estado=disponible&cod_tipo=1&cod_modelo=1&anio_desde=2010&anio_hasta=2030&min_kilometraje=0&max_kilometraje=500000&cedula_propietario=11111112&cod_documento=1&cod_accesorio=1",
            "/api/reportes/mantenimiento?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&estado=finalizado&placa=NONE999&cod_taller=1&min_precio=0&max_precio=50000",
            "/api/reportes/servicios?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&estado=activo&placa=NONE999&cod_servicio=1",
            "/api/reportes/citas?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&estado=Pendiente&cedula_usuario=11111112",
            "/api/reportes/compras_insumos?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&cod_insumo=1&tipo=aceite&cedula_usuario=14094670",
            "/api/reportes/pagos?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&cod_metodo=1&cod_banco=1&estado=aprobado&moneda=USD",
        ],
    )
    def test_cs_rep_04_endpoints_api_activos_todos_modulos(self, cliente, url):
        """CS-REP-04: Todos los endpoints /api/reportes/<modulo> responden HTTP 200 con estructura JSON."""
        _set_sesion(cliente, rol=1)
        resp = cliente.get(url)
        assert resp.status_code == 200
        data = resp.get_json()
        assert "kpis" in data and "graficos" in data and "detalle_tabla" in data

    def test_cs_rep_05_modulo_y_formato_invalidos_retornan_400(self, cliente):
        """CS-REP-05: Módulo o formato de exportación no válidos retornan HTTP 400."""
        _set_sesion(cliente, rol=1)
        assert cliente.get("/api/reportes/desconocido").status_code == 400
        assert cliente.get("/api/reportes/ventas/exportar?formato=txt").status_code == 400
        assert cliente.get("/api/reportes/desconocido/exportar?formato=pdf").status_code == 400

    def test_cs_rep_06_exportar_pdf_disponible(self, cliente):
        """CS-REP-06: Exportación PDF de ventas responde HTTP 200 con archivo PDF válido."""
        _set_sesion(cliente, rol=1)
        resp = cliente.get("/api/reportes/ventas/exportar?formato=pdf")
        assert resp.status_code == 200
        assert "application/pdf" in resp.mimetype
        assert resp.data.startswith(b"%PDF")
        resp.close()

    def test_cs_rep_07_exportar_excel_disponible(self, cliente):
        """CS-REP-07: Exportación Excel de citas responde HTTP 200 con archivo XLSX válido."""
        _set_sesion(cliente, rol=1)
        resp = cliente.get("/api/reportes/citas/exportar?formato=excel")
        assert resp.status_code == 200
        assert "spreadsheetml" in resp.mimetype
        assert resp.data.startswith(b"PK")
        resp.close()

    def test_cs_rep_08_rango_precios_invertido_deberia_retornar_400(self, cliente):
        """
        CS-REP-08 [DEFECTO CICLO 1]: GET /api/reportes/ventas con min_precio > max_precio
        debería retornar HTTP 400, pero actualmente retorna HTTP 200 sin validar el rango numérico.
        """
        _set_sesion(cliente, rol=1)
        resp = cliente.get("/api/reportes/ventas?min_precio=50000&max_precio=100")
        assert resp.status_code == 400
