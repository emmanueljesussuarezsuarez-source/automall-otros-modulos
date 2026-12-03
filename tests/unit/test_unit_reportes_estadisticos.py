# tests/unit/test_unit_reportes_estadisticos.py
import io
import pytest
from unittest.mock import MagicMock
from flask import Flask, Blueprint
from controllers.reportes_estadisticos_controller import estadisticas_bp
from models.reportes import ModeloReportesEstadisticos


@pytest.fixture
def client_reportes():
    """Cliente Flask aislado para probar el módulo de Reportes Estadísticos."""
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "clave_test_reportes"

    auth_bp = Blueprint("auth", __name__)

    @auth_bp.route("/login")
    def login():
        return "Login", 200

    @app.route("/")
    def index():
        return "Inicio", 200

    app.register_blueprint(auth_bp)
    app.register_blueprint(estadisticas_bp)

    with app.test_client() as client:
        yield client


@pytest.fixture
def mock_bd_reportes(monkeypatch):
    """Simula la conexión y cursor de MySQL para ModeloReportesEstadisticos."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = {}
    mock_cursor.fetchall.return_value = []
    mock_conn.cursor.return_value = mock_cursor

    monkeypatch.setattr("models.reportes.ConexionBD.obtener_conexion", lambda: mock_conn)
    return mock_conn, mock_cursor


def _set_sesion(client, cod_rol=1, cedula="14094670", nombre="Admin"):
    with client.session_transaction() as sess:
        sess["cedula_usuario"] = cedula
        sess["usuario_nombre"] = nombre
        sess["cod_rol"] = cod_rol


class TestReportesEstadisticosController:
    def test_pu_rep_01_vista_sin_sesion_redirige_login(self, client_reportes):
        """PU-REP-01: GET /reportes/estadisticas sin sesión redirige a /login."""
        resp = client_reportes.get("/reportes/estadisticas", follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.location

    def test_pu_rep_02_vista_cliente_sin_permisos_deberia_denegar(self, client_reportes, monkeypatch):
        """
        PU-REP-02 [DEFECTO CICLO 1]: GET /reportes/estadisticas con rol cliente (cod_rol=4)
        debería denegar acceso (403 o 302), pero solo tiene @login_required sin validación de permisos.
        """
        _set_sesion(client_reportes, cod_rol=4, cedula="11111112", nombre="Cliente")
        monkeypatch.setattr("controllers.reportes_estadisticos_controller.Bitacora.registrar", lambda *a, **kw: None)
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.render_template",
            lambda tpl, **kw: f"RENDER:{tpl}",
        )
        resp = client_reportes.get("/reportes/estadisticas", follow_redirects=False)
        assert resp.status_code in (302, 403)

    def test_pu_rep_03_vista_admin_registra_bitacora_y_renderiza(self, client_reportes, monkeypatch):
        """PU-REP-03: GET /reportes/estadisticas con admin registra bitácora y renderiza la vista."""
        _set_sesion(client_reportes, cod_rol=1)
        bitacora_calls = []
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.Bitacora.registrar",
            lambda *a, **kw: bitacora_calls.append((a, kw)),
        )
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.render_template",
            lambda tpl, **kw: f"RENDER:{tpl}",
        )
        resp = client_reportes.get("/reportes/estadisticas")
        assert resp.status_code == 200
        assert b"reportes_estadisticos/estadisticas.html" in resp.data
        assert len(bitacora_calls) == 1

    def test_pu_rep_04_api_modulo_invalido_retorna_400(self, client_reportes):
        """PU-REP-04: GET /api/reportes/invalido retorna HTTP 400."""
        _set_sesion(client_reportes, cod_rol=1)
        resp = client_reportes.get("/api/reportes/modulo_falso")
        assert resp.status_code == 400
        assert resp.get_json()["status"] is False

    def test_pu_rep_05_api_modulo_valido_retorna_json_y_bitacora(self, client_reportes, monkeypatch):
        """PU-REP-05: GET /api/reportes/ventas retorna datos estadísticos y registra en bitácora."""
        _set_sesion(client_reportes, cod_rol=1)
        monkeypatch.setattr("controllers.reportes_estadisticos_controller.Bitacora.registrar", lambda *a, **kw: None)
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.Reporte",
            lambda: MagicMock(generar_estadisticas=lambda mod, p: {"kpis": [], "graficos": [], "detalle_tabla": {"columnas": [], "filas": []}}),
        )
        resp = client_reportes.get("/api/reportes/ventas?fecha_desde=2026-01-01")
        assert resp.status_code == 200
        assert "kpis" in resp.get_json()

    def test_pu_rep_06_api_error_en_modelo_retorna_400(self, client_reportes, monkeypatch):
        """PU-REP-06: GET /api/reportes/ventas retorna HTTP 400 si el modelo devuelve 'error'."""
        _set_sesion(client_reportes, cod_rol=1)
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.Reporte",
            lambda: MagicMock(generar_estadisticas=lambda mod, p: {"error": "Fallo SQL"}),
        )
        resp = client_reportes.get("/api/reportes/ventas")
        assert resp.status_code == 400
        assert resp.get_json()["error"] == "Fallo SQL"

    def test_pu_rep_07_exportar_formato_y_modulo_invalido(self, client_reportes):
        """PU-REP-07: GET /api/reportes/<modulo>/exportar valida formato y módulo."""
        _set_sesion(client_reportes, cod_rol=1)
        resp_fmt = client_reportes.get("/api/reportes/ventas/exportar?formato=csv")
        assert resp_fmt.status_code == 400

        resp_mod = client_reportes.get("/api/reportes/falso/exportar?formato=pdf")
        assert resp_mod.status_code == 400

    def test_pu_rep_08_exportar_error_datos_retorna_400(self, client_reportes, monkeypatch):
        """PU-REP-08: GET /api/reportes/ventas/exportar retorna 400 si el modelo retorna error."""
        _set_sesion(client_reportes, cod_rol=1)
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.Reporte",
            lambda: MagicMock(generar_estadisticas=lambda mod, p: {"error": "Error generando datos"}),
        )
        resp = client_reportes.get("/api/reportes/ventas/exportar?formato=pdf")
        assert resp.status_code == 400

    def test_pu_rep_09_exportar_pdf_y_excel_exitosos(self, client_reportes, monkeypatch):
        """PU-REP-09: GET /api/reportes/ventas/exportar genera PDF y Excel, notifica y envía archivo."""
        _set_sesion(client_reportes, cod_rol=1)
        monkeypatch.setattr("controllers.reportes_estadisticos_controller.Bitacora.registrar", lambda *a, **kw: None)
        monkeypatch.setattr("controllers.reportes_estadisticos_controller.NotificacionManager.crear_multiple", lambda **kw: None)
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.Reporte",
            lambda: MagicMock(generar_estadisticas=lambda mod, p: {"kpis": [], "graficos": [], "detalle_tabla": {"columnas": [], "filas": []}}),
        )
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.GeneradorReportes.generar_pdf",
            staticmethod(lambda mod, datos: io.BytesIO(b"%PDF-1.4 dummy")),
        )
        monkeypatch.setattr(
            "controllers.reportes_estadisticos_controller.GeneradorReportes.generar_excel",
            staticmethod(lambda mod, datos: io.BytesIO(b"PK dummy xlsx")),
        )

        resp_pdf = client_reportes.get("/api/reportes/ventas/exportar?formato=pdf")
        assert resp_pdf.status_code == 200
        assert "application/pdf" in resp_pdf.mimetype

        resp_xls = client_reportes.get("/api/reportes/ventas/exportar?formato=excel")
        assert resp_xls.status_code == 200
        assert "spreadsheetml" in resp_xls.mimetype


class TestModeloReportesEstadisticos:
    @pytest.mark.parametrize(
        "modulo,filtros",
        [
            ("ventas", {"placa": "ABC123", "fecha_desde": "2026-01-01", "fecha_hasta": "2026-12-31", "tipo_venta": "contado", "estado": "pagada", "cedula_usuario": "11111112", "min_precio": "100", "max_precio": "50000", "con_poder": "1", "con_traspaso": "0"}),
            ("ventas", {"con_poder": "0", "con_traspaso": "1"}),
            ("vehiculos", {"placa": "ABC123", "estado": "disponible", "cod_tipo": "1", "cod_modelo": "1", "anio_desde": "2015", "anio_hasta": "2025", "min_kilometraje": "0", "max_kilometraje": "100000", "cedula_propietario": "11111112", "cod_documento": "1", "cod_accesorio": "1"}),
            ("mantenimiento", {"fecha_desde": "2026-01-01", "fecha_hasta": "2026-12-31", "estado": "finalizado", "placa": "ABC123", "cod_taller": "1", "min_precio": "10", "max_precio": "5000"}),
            ("servicios", {"fecha_desde": "2026-01-01", "fecha_hasta": "2026-12-31", "estado": "activo", "placa": "ABC123", "cod_servicio": "1"}),
            ("citas", {"fecha_desde": "2026-01-01", "fecha_hasta": "2026-12-31", "estado": "Pendiente", "cedula_usuario": "11111112"}),
            ("compras_insumos", {"fecha_desde": "2026-01-01", "fecha_hasta": "2026-12-31", "cod_insumo": "1", "tipo": "aceite", "cedula_usuario": "14094670"}),
            ("pagos", {"fecha_desde": "2026-01-01", "fecha_hasta": "2026-12-31", "cod_metodo": "1", "cod_banco": "1", "estado": "aprobado", "moneda": "USD"}),
        ],
    )
    def test_pu_rep_10_generar_estadisticas_todos_los_modulos(self, mock_bd_reportes, modulo, filtros):
        """PU-REP-10: Verifica la estructura (kpis, graficos, detalle_tabla) de los 7 módulos con filtros."""
        modelo = ModeloReportesEstadisticos()
        res = modelo.generar_estadisticas(modulo, filtros)
        assert "error" not in res
        assert "kpis" in res and len(res["kpis"]) >= 1
        assert "graficos" in res and len(res["graficos"]) >= 1
        assert "detalle_tabla" in res

    def test_pu_rep_11_modulo_invalido_y_excepcion_bd(self, mock_bd_reportes):
        """PU-REP-11: generar_estadisticas maneja módulo desconocido y excepciones de BD."""
        mock_conn, mock_cursor = mock_bd_reportes
        modelo = ModeloReportesEstadisticos()

        res_inv = modelo.generar_estadisticas("no_existe", {})
        assert "error" in res_inv

        mock_cursor.execute.side_effect = RuntimeError("Conexión perdida")
        res_err = modelo.generar_estadisticas("ventas", {})
        assert "error" in res_err
        assert "Conexión perdida" in res_err["error"]

    def test_pu_rep_12_cierra_conexion_bd_tras_generar_estadisticas(self, mock_bd_reportes):
        """
        PU-REP-12 [DEFECTO CICLO 1]: ModeloReportesEstadisticos debería cerrar la conexión/cursor
        al finalizar generar_estadisticas() para evitar fugas de conexiones en MySQL.
        """
        mock_conn, _ = mock_bd_reportes
        modelo = ModeloReportesEstadisticos()
        modelo.generar_estadisticas("citas", {})
        assert mock_conn.close.called
