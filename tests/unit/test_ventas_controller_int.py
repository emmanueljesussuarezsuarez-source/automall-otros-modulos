from datetime import date, datetime
from decimal import Decimal
import json
import pytest
from flask import Flask, Blueprint

from controllers.venta_controller import ventas_bp
from models.ventas import (
    Ventas,
    _generar_lista_cuotas,
    _parsear_fecha_segura,
    _sumar_mes_seguro,
)
from models.vehiculo import Vehiculo
from models.bitacora import Bitacora
from models.db import ConexionBD
from utils import permisos as permisos_utils
from utils.notificaciones_manager import NotificacionManager


@pytest.fixture
def app():
    app = Flask(__name__)
    app.secret_key = "clave-solo-para-pruebas"
    app.config["TESTING"] = True

    @app.route("/")
    def index():
        return "Inicio"

    auth_bp = Blueprint("auth", __name__)

    @auth_bp.route("/login")
    def login():
        return "Login"

    app.register_blueprint(auth_bp)
    app.register_blueprint(ventas_bp)

    return app


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: PROPIEDADES Y HELPERS DEL MODELO VENTAS
# ==============================================================================

def test_integration_modelo_ventas_propiedades_y_helpers():
    """Cubre todos los getters (@property), parseo de cuotas y helpers de fechas/cuotas."""
    # Helpers de fechas
    assert _sumar_mes_seguro(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert _parsear_fecha_segura(None) is None
    assert _parsear_fecha_segura(datetime(2026, 12, 2, 15, 30)) == date(2026, 12, 2)
    assert _parsear_fecha_segura(date(2026, 12, 2)) == date(2026, 12, 2)
    assert _parsear_fecha_segura("2026-12-02") == date(2026, 12, 2)
    assert _parsear_fecha_segura("fecha-invalida") is None

    # Generador de cuotas sin fecha_inicio (semanal, quincenal, mensual) y saldo <= 0
    assert _generar_lista_cuotas(0, 3, "Mensual", None) == []
    cuotas_sem = _generar_lista_cuotas(300, 3, "Semanal", None)
    assert len(cuotas_sem) == 3
    assert sum(c["monto_cuota"] for c in cuotas_sem) == 300.0

    cuotas_qui = _generar_lista_cuotas(200, 2, "Quincenal", None)
    assert len(cuotas_qui) == 2
    assert (
        _parsear_fecha_segura(cuotas_qui[1]["fecha_vencimiento"])
        - _parsear_fecha_segura(cuotas_qui[0]["fecha_vencimiento"])
    ).days == 15

    cuotas_men = _generar_lista_cuotas(100, 2, "Mensual", None)
    assert len(cuotas_men) == 2

    # Instancia con cuotas en JSON string válido y propiedades
    cuotas_json = json.dumps([
        {"numero_cuota": 1, "monto_cuota": 500, "fecha_vencimiento": "2027-01-10"}
    ])
    venta_credito = Ventas({
        "cedula_cliente": "V-111",
        "placa": "ABC123",
        "tipo_venta": "credito",
        "poder": True,
        "traspaso_papel": False,
        "monto_recibido": 1000,
        "precio_vehiculo": 1500,
        "deuda_pendiente": 500,
        "fecha_vencimiento": "2027-01-10",
        "tasa_interes": 5,
        "frecuencia_pago": "quincenal",
        "cantidad_cuotas": 1,
        "fecha_inicio_cuotas": "2027-01-10",
        "cuotas": cuotas_json,
        "cod_metodo": "3",
        "cod_moneda": "1",
        "cod_banco": "2",
        "cod_mon_digital": None,
        "refencia": "REF-ALT",
    })

    assert venta_credito.cedula_cliente == "V-111"
    assert venta_credito.placa == "ABC123"
    assert venta_credito.tipo_venta == "credito"
    assert venta_credito.poder == 1
    assert venta_credito.traspaso_papel == 0
    assert venta_credito.monto_recibido == 1000.0
    assert venta_credito.precio_total == 1500.0
    assert venta_credito.deuda_pendiente == 500.0
    assert venta_credito.fecha_vencimiento == "2027-01-10"
    assert venta_credito.tasa_interes == 5.0
    assert venta_credito.frecuencia_pago == "Quincenal"
    assert venta_credito.cantidad_cuotas == 1
    assert venta_credito.fecha_inicio_cuotas == "2027-01-10"
    assert len(venta_credito.cuotas) == 1
    assert venta_credito.cod_metodo == "3"
    assert venta_credito.cod_moneda == "1"
    assert venta_credito.cod_banco == "2"
    assert venta_credito.cod_mon_digital is None
    assert venta_credito.referencia == "REF-ALT"

    # JSON de cuotas inválido y tipo no lista
    venta_json_malo = Ventas({"cuotas": "{json-invalido"})
    assert venta_json_malo.cuotas == []
    venta_no_lista = Ventas({"cuotas": 12345})
    assert venta_no_lista.cuotas == []


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: VISTA DE REGISTRO Y LISTADO (GET)
# ==============================================================================

def test_integration_vista_registro_get_y_tasa_fallbacks(app, mocker):
    """Integración: GET /ventas/registrar_venta carga catálogos, tasa_actual y sus fallbacks."""
    client = app.test_client()

    # Sin sesión (@login_required)
    assert client.get("/ventas/registrar_venta").status_code == 302

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = []
    mock_cursor.fetchone.return_value = {"valor": Decimal("45.50")}
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mocker.patch.object(Vehiculo, "obtener_vehiculos_disponibles", return_value=[])
    mock_render = mocker.patch("controllers.venta_controller.render_template", return_value="Vista Registro HTML")

    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    # Caso 1: tasa encontrada
    response = client.get("/ventas/registrar_venta")
    assert response.status_code == 200
    assert mock_render.call_args.kwargs["tasa_actual"] == 45.5

    # Caso 2: tabla tasa_cambio vacía -> 0.0
    mock_cursor.fetchone.return_value = None
    assert client.get("/ventas/registrar_venta").status_code == 200
    assert mock_render.call_args.kwargs["tasa_actual"] == 0.0

    # Caso 3: excepción al consultar tasa_actual -> 0.0 (en última llamada de vista_registro)
    mock_cursor.execute.side_effect = [None, None, None, None, None, Exception("Error tasa")]
    assert client.get("/ventas/registrar_venta").status_code == 200
    assert mock_render.call_args.kwargs["tasa_actual"] == 0.0


def test_integration_listado_ventas_get_casos_completos(app, monkeypatch, mocker):
    """Integración: GET /ventas/lista_ventas cubre éxito, fallo BD seguridad, lista vacía y error SQL."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_render = mocker.patch("controllers.venta_controller.render_template", return_value="Lista Ventas HTML")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    # Caso 1: Con ventas, cuotas y clientes
    mock_cursor.fetchall.side_effect = [
        [{"cod_venta": 1, "cod_cuentas": 10, "placa": "ABC123", "cedula_usuario": "V-5555"}],
        [{"cod_cuota": 1, "cod_cuentas": 10, "numero_cuota": 1, "estado": "Pendiente", "estado_actual": "Pendiente"}],
    ]
    mock_cursor_seg.fetchall.return_value = [
        {"cedula_usuario": "V-5555", "nombre": "Ana", "apellido": "Gómez"}
    ]
    res_1 = client.get("/ventas/lista_ventas")
    assert res_1.status_code == 200
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=2, cod_modulo=14)
    ventas_render = mock_render.call_args.kwargs["ventas"]
    assert ventas_render[0]["nombre_cliente"] == "Ana Gómez"
    assert len(ventas_render[0]["cuotas"]) == 1

    # Caso 2: Lista vacía (no consulta cuotas) y error en conexión de seguridad (advertencia)
    mock_cursor.fetchall.side_effect = [[]]
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", side_effect=Exception("Seguridad caída"))
    res_2 = client.get("/ventas/lista_ventas")
    assert res_2.status_code == 200
    assert mock_render.call_args.kwargs["ventas"] == []

    # Caso 3: Error en consulta principal -> retorna []
    mock_cursor.execute.side_effect = Exception("Error SQL ventas")
    res_3 = client.get("/ventas/lista_ventas")
    assert res_3.status_code == 200
    assert mock_render.call_args.kwargs["ventas"] == []


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: APIS DE BÚSQUEDA (CLIENTE Y VEHÍCULO)
# ==============================================================================

def test_integration_api_buscar_cliente_encontrado_y_404(app, mocker):
    """Integración: GET /ventas/api/cliente/<termino> retorna 200 si existe o 404 si no coincide."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Operador"

    mock_cursor.fetchone.return_value = {
        "cedula_usuario": "V-5555", "nombre": "Ana", "apellido": "Gómez",
        "telefono": "0414", "correo": "ana@mail.com", "direccion": "Este"
    }
    res_ok = client.get("/ventas/api/cliente/Ana")
    assert res_ok.status_code == 200
    assert res_ok.get_json()["exito"] is True
    assert res_ok.get_json()["cedula"] == "V-5555"

    mock_cursor.fetchone.return_value = None
    res_404 = client.get("/ventas/api/cliente/NoExiste")
    assert res_404.status_code == 404
    assert res_404.get_json()["exito"] is False


def test_integration_api_buscar_vehiculo_encontrado_y_404(app, mocker):
    """Integración: GET /ventas/api/vehiculo/<placa> normaliza placa, convierte Decimal y maneja 404."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Operador"

    mock_cursor.fetchone.return_value = {"placa": "ABC123", "precio": Decimal("14500.00")}
    res_ok = client.get("/ventas/api/vehiculo/abc123")
    assert res_ok.status_code == 200
    assert res_ok.get_json()["exito"] is True
    assert res_ok.get_json()["vehiculo"]["precio"] == 14500.0

    mock_cursor.fetchone.return_value = None
    res_404 = client.get("/ventas/api/vehiculo/ZZZ999")
    assert res_404.status_code == 404
    assert res_404.get_json()["exito"] is False


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: API REGISTRO RÁPIDO DE CLIENTE (POST)
# ==============================================================================

def test_integration_api_registrar_cliente_rapido_exitoso_y_fallo_bitacora(app, monkeypatch, mocker):
    """Integración: POST /ventas/api/cliente/registrar crea cliente (201) aunque falle bitácora."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_cliente_instance = mocker.MagicMock()
    mock_cliente_instance.registrar_cliente_db.return_value = {"status": True}
    mocker.patch("controllers.venta_controller.ClienteModel", return_value=mock_cliente_instance)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    datos_cliente = {
        "cedula": "V-99887766",
        "nombre": "Carlos",
        "apellido": "Pérez",
        "telefono": "04141234567",
        "direccion": "Barquisimeto",
        "correo": "carlos@email.com"
    }

    response = client.post("/ventas/api/cliente/registrar", json=datos_cliente)
    assert response.status_code == 201
    assert response.get_json()["exito"] is True
    mock_bitacora.assert_called_once_with("V-12345678", 1, 17)

    # Si falla bitácora, igual responde 201
    mock_bitacora.side_effect = Exception("Error bitacora")
    response_warn = client.post("/ventas/api/cliente/registrar", json=datos_cliente)
    assert response_warn.status_code == 201
    assert response_warn.get_json()["exito"] is True


def test_integration_api_registrar_cliente_errores_400_y_500(app, monkeypatch, mocker):
    """Integración: Maneja campos faltantes (400), fallo de negocio BD (400) y excepción (500)."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    res_faltan = client.post("/ventas/api/cliente/registrar", json={"cedula": "V-99887766", "nombre": "Carlos"})
    assert res_faltan.status_code == 400
    assert "Completa los siguientes campos" in res_faltan.get_json()["mensaje"]

    datos_completos = {
        "cedula": "V-99887766", "nombre": "Carlos", "apellido": "Pérez",
        "telefono": "0414", "direccion": "Centro", "correo": "c@mail.com"
    }

    mock_cliente = mocker.MagicMock()
    mock_cliente.registrar_cliente_db.return_value = {"status": False, "mensaje": "La cédula ya existe."}
    mocker.patch("controllers.venta_controller.ClienteModel", return_value=mock_cliente)
    res_neg = client.post("/ventas/api/cliente/registrar", json=datos_completos)
    assert res_neg.status_code == 400
    assert res_neg.get_json()["mensaje"] == "La cédula ya existe."
    mock_bitacora.assert_not_called()

    mock_cliente.registrar_cliente_db.side_effect = RuntimeError("Error BD clientes")
    res_500 = client.post("/ventas/api/cliente/registrar", json=datos_completos)
    assert res_500.status_code == 500
    assert res_500.get_json()["exito"] is False


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: REGISTRAR VENTA COMPLETA (POST /ventas/registrar_venta)
# ==============================================================================

def test_integration_registrar_venta_contado_metodos_pago_y_error_metodo(app, monkeypatch, mocker):
    """Integración: Cubre pagos en efectivo, banco, digital y error por método no reconocido."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear_multiple")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    # 1. Contado en efectivo (método '2')
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[105, 205, 305, 405])
    mock_conexion.cursor.return_value = mock_cursor
    res_ef = client.post("/ventas/registrar_venta", json={
        "cedula_cliente": "V-99887766", "placa": "ABC123A", "tipo_venta": "contado",
        "monto_recibido": 15000, "precio_vehiculo": 15000, "cod_metodo": "2", "cod_moneda": 1
    })
    assert res_ef.status_code == 200
    assert res_ef.get_json()["cod_venta"] == 105
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=1, cod_modulo=14)
    mock_notif.assert_called_once()

    # 2. Contado bancario (método '3')
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[107, 207, 307, 407])
    res_ban = client.post("/ventas/registrar_venta", json={
        "cedula_cliente": "V-99887766", "placa": "ABC123A", "tipo_venta": "contado",
        "monto_recibido": 15000, "precio_vehiculo": 15000, "cod_metodo": "3",
        "cod_moneda": 2, "cod_banco": 1, "referencia": "123456"
    })
    assert res_ban.status_code == 200
    assert any("INSERT INTO det_banco" in c.args[0] for c in mock_cursor.execute.call_args_list)

    # 3. Contado digital (método '1')
    mock_cursor.execute.reset_mock()
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[108, 208, 308, 408])
    res_dig = client.post("/ventas/registrar_venta", json={
        "cedula_cliente": "V-99887766", "placa": "ABC123A", "tipo_venta": "contado",
        "monto_recibido": 15000, "precio_vehiculo": 15000, "cod_metodo": "1",
        "cod_mon_digital": 2, "referencia": "BIN-999"
    })
    assert res_dig.status_code == 200
    assert any("INSERT INTO det_nom_digital" in c.args[0] for c in mock_cursor.execute.call_args_list)

    # 4. Método no reconocido -> rollback y 400
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[109, 209, 309, 409])
    res_bad_met = client.post("/ventas/registrar_venta", json={
        "cedula_cliente": "V-99887766", "placa": "ABC123A", "tipo_venta": "contado",
        "monto_recibido": 15000, "precio_vehiculo": 15000, "cod_metodo": "99"
    })
    assert res_bad_met.status_code == 400
    assert "Método de pago no reconocido" in res_bad_met.get_json()["mensaje"]
    mock_conexion.rollback.assert_called_once()


def test_integration_registrar_venta_credito_cuotas_generadas_y_personalizadas(app, monkeypatch, mocker):
    """Integración: Registra crédito con cuotas generadas y personalizadas; resiste fallo de notificación."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")
    mocker.patch.object(NotificacionManager, "crear_multiple", side_effect=Exception("Fallo notif"))

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    # 1. Crédito sin cuotas personalizadas (genera automáticamente)
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[106, 206])
    res_auto = client.post("/ventas/registrar_venta", json={
        "cedula_cliente": "V-99887766", "placa": "ABC123A", "tipo_venta": "credito",
        "monto_recibido": 0, "precio_vehiculo": 15000, "tasa_interes": 10,
        "frecuencia_pago": "Mensual", "cantidad_cuotas": 3, "fecha_inicio_cuotas": "2027-01-15"
    })
    assert res_auto.status_code == 200
    assert len([c for c in mock_cursor.execute.call_args_list if "INSERT INTO cuotas" in c.args[0]]) == 3

    # 2. Crédito con cuotas personalizadas
    mock_cursor.execute.reset_mock()
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[110, 210])
    res_custom = client.post("/ventas/registrar_venta", json={
        "cedula_cliente": "V-99887766", "placa": "ABC123A", "tipo_venta": "credito",
        "monto_recibido": 0, "precio_vehiculo": 1000, "tasa_interes": 0,
        "frecuencia_pago": "Quincenal", "cantidad_cuotas": 2,
        "cuotas": [
            {"numero_cuota": 1, "monto_cuota": 400, "fecha_vencimiento": "2027-02-01"},
            {"numero_cuota": 2, "monto_cuota": 600, "fecha_vencimiento": "2027-02-15"},
        ]
    })
    assert res_custom.status_code == 200
    assert len([c for c in mock_cursor.execute.call_args_list if "INSERT INTO cuotas" in c.args[0]]) == 2


def test_integration_registrar_venta_errores_400_401_y_500(app, monkeypatch, mocker):
    """Integración: JSON vacío (400), falta cedula_usuario (401), fallo validación (400) y error (500)."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear_multiple")
    client = app.test_client()

    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1

    res_401 = client.post("/ventas/registrar_venta", json={"placa": "ABC123A"})
    assert res_401.status_code == 401

    with client.session_transaction() as sess:
        sess["cedula_usuario"] = "V-12345678"

    res_vacio = client.post("/ventas/registrar_venta", json={})
    assert res_vacio.status_code == 400
    assert res_vacio.get_json()["exito"] is False

    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": False, "error": "Placa inválida"})
    res_val = client.post("/ventas/registrar_venta", json={"placa": "X"})
    assert res_val.status_code == 400
    assert res_val.get_json()["mensaje"] == "Placa inválida"
    mock_notif.assert_not_called()

    res_500 = client.post("/ventas/registrar_venta", json={"monto_recibido": "no-es-numero"})
    assert res_500.status_code == 500
    assert res_500.get_json()["exito"] is False


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: FACTURA PDF (MODELO + CONTROLADOR REALES)
# ==============================================================================

def test_integration_generar_factura_pdf_completo_y_errores(app, mocker):
    """Integración: GET /ventas/factura/<cod_venta> ejecuta obtener_datos_factura real y genera PDF."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Operador"

    # 1. Venta no encontrada -> 404
    mock_cursor.fetchone.return_value = None
    assert client.get("/ventas/factura/999").status_code == 404

    # 2. Venta a crédito completa con logo, 14 documentos, cuotas, pagos, fechas date/datetime y non-latin-1
    mocker.patch("controllers.venta_controller.os.path.exists", return_value=True)
    mock_pdf_image = mocker.patch("controllers.venta_controller.FPDF.image")
    venta_full = {
        "cod_venta": 15, "estado_venta": "procesada", "fecha_venta": date(2026, 12, 1),
        "tipo_venta": "credito", "cedula_cliente": "V-123456", "placa": "ABC123",
        "poder": 1, "traspaso_papel": 1, "precio": Decimal("10000.00"),
        "anio": 2022, "color": "Blanco", "marca": "Toyota", "modelo": "Corolla",
        "tipo_vehiculo": "Sedan", "cod_cuentas": 50, "deuda_total": Decimal("10500.00"),
        "monto_inicial": Decimal("2000.00"), "tasa_interes": Decimal("5.00"),
        "frecuencia_pago": "Mensual", "cantidad_cuotas": 2,
        "saldo_pendiente": Decimal("8500.00"), "estado_cuenta": "pendiente",
        "original_totalPropiedad": 1, "experticia_transito": 1, "certificado_origen": 1,
        "carnet_circulacion": 1, "reserva_dominio": 1, "garantia_vehiculo": 1,
        "certificado_garantia": 1, "manual_vehiculoGarantia": 1, "finiquito": 1,
        "resguardo": 1, "fecha_transferencia": 1, "seguro": 1, "factura_compra": 1,
        "otro_documento": "Carta \u2014 Especial",
    }
    mock_cursor.fetchone.side_effect = [venta_full, {"total_pagado": Decimal("2000.00")}]
    mock_cursor.fetchall.side_effect = [
        [
            {
                "cod_pagos": None, "monto_abonado": Decimal("2000.00"),
                "fecha_pago": datetime(2026, 12, 1, 14, 30), "referencia": "",
                "cod_metodo": "2", "cod_moneda": "1"
            }
        ],
        [
            {"numero_cuota": 1, "monto_cuota": 4250.0, "monto_pagado": 0.0, "fecha_vencimiento": date(2027, 1, 1), "estado_actual": "Pendiente"},
            {"numero_cuota": 2, "monto_cuota": 4250.0, "monto_pagado": 0.0, "fecha_vencimiento": "2027-02-01", "estado_actual": "Pendiente"},
        ],
    ]
    mock_cursor_seg.fetchone.return_value = {
        "cedula_usuario": "V-123456", "nombre": "Luis", "apellido": "Pérez",
        "telefono": "04141234567", "direccion": "Av. Principal \u2014 Centro", "correo": "luis@mail.com"
    }

    res_pdf_full = client.get("/ventas/factura/15")
    assert res_pdf_full.status_code == 200
    assert res_pdf_full.content_type == "application/pdf"
    assert res_pdf_full.data.startswith(b"%PDF")
    mock_pdf_image.assert_called_once()

    # 3. Venta contado sin logo, sin cod_cuentas, sin cliente en BD, 1 solo documento (cantidad impar), sin pagos
    mocker.patch("controllers.venta_controller.os.path.exists", return_value=False)
    venta_impar = {
        "cod_venta": 16, "estado_venta": "procesada", "fecha_venta": None,
        "tipo_venta": "contado", "cedula_cliente": "V-000", "placa": "XYZ999",
        "poder": 0, "traspaso_papel": 0, "precio": Decimal("5000.00"),
        "anio": 2020, "color": "Gris", "marca": "Ford", "modelo": "Fiesta",
        "tipo_vehiculo": "Sedan", "cod_cuentas": None, "deuda_total": Decimal("5000.00"),
        "tasa_interes": Decimal("0.00"), "saldo_pendiente": Decimal("0.00"),
        "estado_cuenta": "pagado", "original_totalPropiedad": 1, "otro_documento": None,
    }
    mock_cursor.fetchone.side_effect = [venta_impar, {"total_pagado": Decimal("0.00")}]
    mock_cursor.fetchall.side_effect = [[]]
    mock_cursor_seg.fetchone.return_value = None

    res_pdf_contado = client.get("/ventas/factura/16")
    assert res_pdf_contado.status_code == 200
    assert res_pdf_contado.data.startswith(b"%PDF")

    # 4. Venta sin ningún documento registrado
    venta_sin_docs = dict(venta_impar, original_totalPropiedad=0, fecha_venta="2026-12-01")
    mock_cursor.fetchone.side_effect = [venta_sin_docs, {"total_pagado": Decimal("0.00")}]
    mock_cursor.fetchall.side_effect = [[]]
    mock_cursor_seg.fetchone.return_value = None
    res_pdf_sin_docs = client.get("/ventas/factura/17")
    assert res_pdf_sin_docs.status_code == 200

    # 5. Excepción SQL en obtener_datos_factura -> retorna None -> 404
    mock_cursor.execute.side_effect = Exception("Error SQL factura")
    assert client.get("/ventas/factura/18").status_code == 404

    # 6. Excepción antes de abrir conexión/cursor (cubre ramas finally cuando son None)
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert client.get("/ventas/factura/19").status_code == 404


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: ANULAR Y EDITAR VENTA
# ==============================================================================

def test_integration_eliminar_venta_casos_completos(app, monkeypatch, mocker):
    """Integración: POST /ventas/eliminar/<id> cubre con placa, sin placa, fallo notif y error SQL."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    # 1. Éxito con placa encontrada
    mock_cursor.fetchone.return_value = {"placa": "ABC123A"}
    res_ok = client.post("/ventas/eliminar/10", follow_redirects=False)
    assert res_ok.status_code == 302
    assert res_ok.location.endswith("/ventas/lista_ventas")
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=4, cod_modulo=14)
    mock_conexion.commit.assert_called_once()
    mock_notif.assert_called_once()

    # 2. Éxito sin registro det_venta (res is None) y fallo de NotificacionManager
    mock_cursor.fetchone.return_value = None
    mock_notif.side_effect = Exception("Fallo notif")
    res_sin_placa = client.post("/ventas/eliminar/11", follow_redirects=False)
    assert res_sin_placa.status_code == 302

    # 3. Fallo SQL -> rollback, flash danger
    mock_notif.reset_mock()
    mock_notif.side_effect = None
    mock_cursor.execute.side_effect = Exception("Error SQL")
    res_fail = client.post("/ventas/eliminar/10", follow_redirects=False)
    assert res_fail.status_code == 302
    mock_conexion.rollback.assert_called_once()
    mock_notif.assert_not_called()
    with client.session_transaction() as sess:
        flashes = sess.get("_flashes", [])
        assert any(cat == "danger" for cat, _ in flashes)


def test_integration_editar_venta_casos_completos(app, monkeypatch, mocker):
    """Integración: POST /ventas/editar cubre todas las ramas de Ventas.actualizar y del controlador."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    venta_credito = {
        "tipo_venta": "credito", "cod_cuentas": 1, "deuda_total": 1200.0,
        "frecuencia_pago": "Mensual", "cantidad_cuotas": 2, "fecha_inicio_cuotas": None,
    }

    # 1. Éxito regenerando cuotas y autocompletando fecha_vencimiento/fecha_inicio_cuotas
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})
    mock_cursor.fetchone.side_effect = [venta_credito, {"total_pagado": 100.0}, {"con_pagos": 0}]
    res_ok = client.post("/ventas/editar", data={"cod_venta": "3", "deuda_total": "1000.0", "cantidad_cuotas": "2"})
    assert res_ok.status_code == 302
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=3, cod_modulo=14)
    mock_notif.assert_called_once()

    # 2. Éxito cuando ya existen cuotas con pagos (con_pagos > 0) y falla notificación
    mock_notif.side_effect = Exception("Fallo notif editar")
    mock_cursor.fetchone.side_effect = [venta_credito, {"total_pagado": 200.0}, {"con_pagos": 1}]
    res_con_pagos = client.post("/ventas/editar", data={
        "cod_venta": "3", "deuda_total": "1000.0", "fecha_vencimiento": "2026-12-30"
    })
    assert res_con_pagos.status_code == 302
    assert any("UPDATE cuentas_por_cobrar" in c.args[0] for c in mock_cursor.execute.call_args_list)

    # 3. Venta no existe
    mock_cursor.fetchone.side_effect = [None]
    res_no_existe = client.post("/ventas/editar", data={"cod_venta": "999"})
    assert res_no_existe.status_code == 302

    # 4. Venta de contado (no editable)
    mock_cursor.fetchone.side_effect = [dict(venta_credito, tipo_venta="contado")]
    res_contado = client.post("/ventas/editar", data={"cod_venta": "4", "deuda_total": "1000"})
    assert res_contado.status_code == 302

    # 5. Deuda total menor al monto ya pagado
    mock_cursor.fetchone.side_effect = [venta_credito, {"total_pagado": 1500.0}]
    res_menor = client.post("/ventas/editar", data={"cod_venta": "3", "deuda_total": "1000.0"})
    assert res_menor.status_code == 302

    # 6. Falla validación previa
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": False, "error": "Monto inválido"})
    mock_cursor.fetchone.side_effect = [venta_credito]
    res_val = client.post("/ventas/editar", data={"cod_venta": "3"})
    assert res_val.status_code == 302

    # 7. Excepción SQL en actualizar -> rollback
    mock_cursor.execute.side_effect = Exception("Error SQL editar")
    res_sql = client.post("/ventas/editar", data={"cod_venta": "3"})
    assert res_sql.status_code == 302
    mock_conexion.rollback.assert_called_once()


def test_integration_ventas_rutas_protegidas_sin_permiso(app, monkeypatch, mocker):
    """Integración: Verifica bloqueo de permisos en registrar, eliminar, editar y registro rápido de cliente."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Vendedor"
        sess["cod_rol"] = 3
        sess["cedula_usuario"] = "V-333"

    assert client.post("/ventas/api/cliente/registrar", json={"cedula": "V-123"}).status_code in (302, 401, 403)
    assert client.post("/ventas/registrar_venta", json={"placa": "ABC123"}).status_code in (302, 401, 403)
    assert client.post("/ventas/eliminar/10").status_code in (302, 401, 403)
    assert client.post("/ventas/editar", data={"cod_venta": "3"}).status_code in (302, 401, 403)
    espia_bd.assert_not_called()