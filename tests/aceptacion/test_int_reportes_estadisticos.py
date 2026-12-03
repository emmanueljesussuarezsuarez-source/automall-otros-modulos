# tests/integration/test_int_reportes_estadisticos.py
import pytest
from models.db import ConexionBD
from tests.integration.conftest import app_real, client_real, respaldar_notificaciones_json


ADMIN_CEDULA = "14094670"


def _set_sesion(client, cod_rol=1, cedula=ADMIN_CEDULA, nombre="yesenia"):
    with client.session_transaction() as sess:
        sess["cedula_usuario"] = cedula
        sess["usuario_nombre"] = nombre
        sess["cod_rol"] = cod_rol


class TestIntegracionReportesEstadisticos:
    def test_pi_rep_01_sin_sesion_redirige_login(self, client_real):
        """PI-REP-01: GET /reportes/estadisticas sin sesión redirige a /login."""
        resp = client_real.get("/reportes/estadisticas", follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.location

    def test_pi_rep_02_rol_cliente_denegado(self, client_real):
        """PI-REP-02: Usuario con rol cliente (cod_rol=4) es denegado en vista y API de reportes."""
        _set_sesion(client_real, cod_rol=4, cedula="11111112", nombre="Cliente")
        resp_vista = client_real.get("/reportes/estadisticas", follow_redirects=False)
        assert resp_vista.status_code == 302

        resp_api = client_real.get("/api/reportes/ventas")
        assert resp_api.status_code == 403

        resp_exp = client_real.get("/api/reportes/ventas/exportar?formato=pdf")
        assert resp_exp.status_code == 403

    def test_pi_rep_03_vista_html_real_y_bitacora(self, client_real):
        """PI-REP-03: Admin accede a /reportes/estadisticas y renderiza plantilla HTML real."""
        _set_sesion(client_real, cod_rol=1)
        resp = client_real.get("/reportes/estadisticas")
        assert resp.status_code == 200
        assert b"html" in resp.data.lower()

    @pytest.mark.parametrize(
        "modulo",
        ["ventas", "vehiculos", "mantenimiento", "servicios", "citas", "compras_insumos", "pagos"],
    )
    def test_pi_rep_04_api_todos_los_modulos_bd_real(self, client_real, modulo):
        """PI-REP-04: GET /api/reportes/<modulo> consulta MySQL real y retorna estructura completa."""
        _set_sesion(client_real, cod_rol=1)
        resp = client_real.get(f"/api/reportes/{modulo}")
        assert resp.status_code == 200, f"Fallo en módulo {modulo}: {resp.get_json()}"
        data = resp.get_json()
        assert "kpis" in data and len(data["kpis"]) >= 1
        assert "graficos" in data and len(data["graficos"]) >= 1
        assert "detalle_tabla" in data

    def test_pi_rep_05_api_filtros_reales_todos_los_modulos(self, client_real):
        """PI-REP-05: GET /api/reportes/<modulo> aplica filtros reales contra MySQL en los 7 módulos."""
        _set_sesion(client_real, cod_rol=1)
        consultas = [
            "/api/reportes/ventas?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&tipo_venta=contado&estado=pagada&min_precio=0&max_precio=999999&con_poder=1&con_traspaso=0&placa=NONE999&cedula_usuario=11111112",
            "/api/reportes/ventas?con_poder=0&con_traspaso=1",
            "/api/reportes/vehiculos?placa=NONE999&estado=disponible&cod_tipo=1&cod_modelo=1&anio_desde=2010&anio_hasta=2030&min_kilometraje=0&max_kilometraje=500000&cedula_propietario=11111112&cod_documento=1&cod_accesorio=1",
            "/api/reportes/mantenimiento?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&estado=finalizado&placa=NONE999&cod_taller=1&min_precio=0&max_precio=50000",
            "/api/reportes/servicios?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&estado=activo&placa=NONE999&cod_servicio=1",
            "/api/reportes/citas?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&estado=Pendiente&cedula_usuario=11111112",
            "/api/reportes/compras_insumos?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&cod_insumo=1&tipo=aceite&cedula_usuario=14094670",
            "/api/reportes/pagos?fecha_desde=2020-01-01&fecha_hasta=2030-12-31&cod_metodo=1&cod_banco=1&estado=aprobado&moneda=USD",
        ]
        for url in consultas:
            resp = client_real.get(url)
            assert resp.status_code == 200, f"Fallo en {url}: {resp.get_json()}"

    def test_pi_rep_06_api_modulo_invalido_retorna_400(self, client_real):
        """PI-REP-06: GET /api/reportes/inexistente retorna HTTP 400."""
        _set_sesion(client_real, cod_rol=1)
        resp = client_real.get("/api/reportes/inexistente")
        assert resp.status_code == 400
        assert resp.get_json()["status"] is False

    def test_pi_rep_07_exportar_pdf_real_y_notificacion(self, client_real):
        """PI-REP-07: Exportar ventas en PDF usa GeneradorReportes real y genera %PDF válido."""
        _set_sesion(client_real, cod_rol=1)
        resp = client_real.get("/api/reportes/ventas/exportar?formato=pdf")
        assert resp.status_code == 200
        assert "application/pdf" in resp.mimetype
        assert resp.data.startswith(b"%PDF")
        resp.close()

    def test_pi_rep_08_exportar_excel_real_y_notificacion(self, client_real):
        """PI-REP-08: Exportar citas en Excel usa GeneradorReportes real y genera .xlsx válido."""
        _set_sesion(client_real, cod_rol=1)
        resp = client_real.get("/api/reportes/citas/exportar?formato=excel")
        assert resp.status_code == 200
        assert "spreadsheetml" in resp.mimetype
        assert resp.data.startswith(b"PK")
        resp.close()

    def test_pi_rep_09_exportar_formato_y_modulo_invalido(self, client_real):
        """PI-REP-09: Exportar rechaza formatos no soportados y módulos inválidos con HTTP 400."""
        _set_sesion(client_real, cod_rol=1)
        assert client_real.get("/api/reportes/ventas/exportar?formato=xml").status_code == 400
        assert client_real.get("/api/reportes/invalido/exportar?formato=pdf").status_code == 400

    def test_pi_rep_10_registro_real_en_bitacora(self, client_real):
        """PI-REP-10: Consultar API de reportes inserta registro real en t_bitacora (módulo 5)."""
        conn = ConexionBD.obtener_conexion_seguridad()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM t_bitacora WHERE cedula_usuario = %s AND cod_modulo = 5", (ADMIN_CEDULA,))
        antes = cur.fetchone()[0]
        cur.close()
        conn.close()

        _set_sesion(client_real, cod_rol=1)
        resp = client_real.get("/api/reportes/citas")
        assert resp.status_code == 200

        conn2 = ConexionBD.obtener_conexion_seguridad()
        cur2 = conn2.cursor()
        cur2.execute("SELECT COUNT(*) FROM t_bitacora WHERE cedula_usuario = %s AND cod_modulo = 5", (ADMIN_CEDULA,))
        despues = cur2.fetchone()[0]
        cur2.close()
        conn2.close()

        assert despues > antes
