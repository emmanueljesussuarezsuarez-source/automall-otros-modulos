from datetime import date, datetime
from decimal import Decimal
import pytest
from flask import Flask, Blueprint

from controllers.pago_controller import pagos_bp
from models.pagos import Pagos
from models.ventas import Ventas
from models.tasa import Tasa
from models.db import ConexionBD
from models.bitacora import Bitacora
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
    app.register_blueprint(pagos_bp)

    return app


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: PROPIEDADES, TASA Y CONVERSIÓN DEL MODELO PAGOS
# ==============================================================================

def test_integration_modelo_pagos_propiedades_tasa_y_conversion(mocker):
    """Cubre getters (@property), monto_abonado fallback, obtener_tasa y convertir_a_usd."""
    pago = Pagos({
        "cod_pagos": 7,
        "monto_pago": "",
        "monto_abonado": 250.5,
        "cod_cuentas": 3,
        "cod_cuota": 12,
        "descripcion": "Abono inicial",
        "cod_moneda": 2,
        "cod_metodo": "5",
        "referencia": "REF-99",
        "cod_banco": 4,
        "cod_mon_digital": 1,
        "saldo_actual": 500,
    })

    assert pago.cod_pagos == 7
    assert pago.monto_pago == 250.5
    assert pago.cod_cuentas == 3
    assert pago.cod_cuota == 12
    assert pago.descripcion == "Abono inicial"
    assert pago.cod_moneda == 2
    assert pago.cod_metodo == "5"
    assert pago.referencia == "REF-99"
    assert pago.cod_banco == 4
    assert pago.cod_mon_digital == 1
    assert pago.saldo_actual == 500.0

    # obtener_tasa: éxito, error SQL y error al abrir conexión
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {"valor": Decimal("48.25"), "fecha": date(2026, 12, 2)}
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    assert Pagos.obtener_tasa()["valor"] == Decimal("48.25")

    mock_cursor.execute.side_effect = Exception("Error tasa")
    assert Pagos.obtener_tasa() is None

    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin BD"))
    assert Pagos.obtener_tasa() is None

    # moneda_es_bolivar y convertir_a_usd
    cur = mocker.MagicMock()
    assert Pagos.moneda_es_bolivar(None, cur) is False

    cur.fetchone.return_value = None
    assert Pagos.moneda_es_bolivar(99, cur) is False

    cur.fetchone.return_value = {"nombre_moneda": "Dólar", "simbolo": "$"}
    assert Pagos.convertir_a_usd(100, 1, cur) == (100.0, None)

    # Bolívar sin tasa registrada -> ValueError
    cur.fetchone.side_effect = [{"nombre_moneda": "Bolívar", "simbolo": "Bs"}, None]
    with pytest.raises(ValueError, match="No existe una tasa"):
        Pagos.convertir_a_usd(1000, 2, cur)

    # Bolívar con tasa <= 0 -> ValueError
    cur.fetchone.side_effect = [{"nombre_moneda": "Bolívar", "simbolo": "VES"}, {"valor": -5}]
    with pytest.raises(ValueError, match="no es válida"):
        Pagos.convertir_a_usd(1000, 2, cur)

    # Bolívar con tasa válida -> convierte a USD
    cur.fetchone.side_effect = [{"nombre_moneda": "Bolívar", "simbolo": "Bs"}, {"valor": Decimal("50.00")}]
    usd, tasa_usada = Pagos.convertir_a_usd(1000, 2, cur)
    assert usd == 20.0
    assert tasa_usada == 50.0


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: LISTAR PAGOS Y LISTAR ADMIN
# ==============================================================================

def test_integration_listar_pagos_exitoso_y_error_bd(app, monkeypatch, mocker):
    """Integración: GET /pagos/listar_pagos ejecuta Pagos.obtener_todos + obtener_cuotas_cliente."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    pagos_mock = [{"cod_pagos": 1, "monto_abonado": 100}]
    cuotas_mock = [{"cod_cuota": 1, "numero_cuota": 1, "saldo_cuota": 50.0}]
    mock_cursor.fetchall.side_effect = [pagos_mock, cuotas_mock]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_render = mocker.patch("controllers.pago_controller.render_template", return_value="Lista Pagos HTML")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 3
        sess["cedula_usuario"] = "V-12345678"

    response = client.get("/pagos/listar_pagos")
    assert response.status_code == 200
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=2, cod_modulo=15)
    assert mock_render.call_args.args[0] == "pagos/lista_pagos.html"
    assert mock_render.call_args.kwargs["pagos"] == pagos_mock
    assert mock_render.call_args.kwargs["cuotas"] == cuotas_mock

    # Fallback ante errores SQL en obtener_todos y obtener_cuotas_cliente
    mock_cursor.execute.side_effect = Exception("Error SQL")
    res_err = client.get("/pagos/listar_pagos")
    assert res_err.status_code == 200
    assert mock_render.call_args.kwargs["pagos"] == []
    assert mock_render.call_args.kwargs["cuotas"] == []


def test_integration_listar_pagos_sin_sesion_o_sin_permiso(app, monkeypatch, mocker):
    """Integración: Bloquea /pagos/listar_pagos si falta sesión (@login_required) o permiso."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    client = app.test_client()

    assert client.get("/pagos/listar_pagos").status_code in (302, 401, 403)

    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 3
    assert client.get("/pagos/listar_pagos").status_code in (302, 401, 403)
    espia_bd.assert_not_called()


def test_integration_listar_pagos_admin_casos_completos(app, monkeypatch, mocker):
    """Integración: GET /pagos/listar_admin cubre datos cruzados, listas vacías, sin cédula y error SQL."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)
    mock_render = mocker.patch("controllers.pago_controller.render_template", return_value="Lista Admin HTML")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1

    # Caso 1: Con pagos y cuotas
    mock_cursor.fetchall.side_effect = [
        [{"cod_pagos": 1, "cedula_usuario": "V-111"}],
        [{"cod_cuota": 10, "numero_cuota": 1, "cedula_usuario": "V-111"}],
    ]
    mock_cursor_seg.fetchall.side_effect = [
        [{"cedula_usuario": "V-111", "nombre": "Luis", "apellido": "Sivira", "telefono": "0414", "direccion": "Centro"}],
        [{"cedula_usuario": "V-111", "nombre": "Luis", "apellido": "Sivira"}],
    ]
    assert client.get("/pagos/listar_admin").status_code == 200
    assert mock_render.call_args.kwargs["pagos"][0]["nombre"] == "Luis"
    assert mock_render.call_args.kwargs["cuotas"][0]["nombre_cliente"] == "Luis Sivira"

    # Caso 2: Listas vacías
    mock_cursor.fetchall.side_effect = [[], []]
    assert client.get("/pagos/listar_admin").status_code == 200
    assert mock_render.call_args.kwargs["pagos"] == []
    assert mock_render.call_args.kwargs["cuotas"] == []

    # Caso 3: Pagos sin cedula_usuario (ids_clientes vacío)
    mock_cursor.fetchall.side_effect = [[{"cod_pagos": 2, "cedula_usuario": None}], []]
    assert client.get("/pagos/listar_admin").status_code == 200
    assert mock_render.call_args.kwargs["pagos"][0]["cod_pagos"] == 2

    # Caso 4: Error SQL -> retorna [] en ambos
    mock_cursor.execute.side_effect = Exception("Error SQL admin")
    assert client.get("/pagos/listar_admin").status_code == 200
    assert mock_render.call_args.kwargs["pagos"] == []
    assert mock_render.call_args.kwargs["cuotas"] == []


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: APIs DEUDAS Y CUOTAS
# ==============================================================================

def test_integration_api_obtener_deudas_exitoso_y_error_500(app, monkeypatch, mocker):
    """Integración: Retorna JSON 200 con deudas reales del modelo o 500 si falla la BD."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = [{"cod_cuentas": 5, "placa": "ABC123", "saldo_pendiente": 500.0}]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1

    res_ok = client.get("/pagos/obtener_deudas/V-12345678")
    assert res_ok.status_code == 200
    assert res_ok.get_json()[0]["cod_cuentas"] == 5

    mock_cursor.execute.side_effect = Exception("Fallo consulta deudas")
    res_err = client.get("/pagos/obtener_deudas/V-12345678")
    assert res_err.status_code == 500
    assert "Fallo consulta deudas" in res_err.get_json()["error"]


def test_integration_api_obtener_cuotas_cuenta_200_404_y_500(app, mocker):
    """Integración: GET /pagos/api/cuotas/<cod_cuentas> retorna 200, 404 o 500."""
    client = app.test_client()
    assert client.get("/pagos/api/cuotas/1").status_code in (302, 401, 403)

    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {
        "cod_cuentas": 5,
        "cedula_cliente": "V-123",
        "placa": "ABC123",
        "frecuencia_pago": "Quincenal",
        "cantidad_cuotas": 4,
    }
    mock_cursor.fetchall.return_value = [
        {
            "cod_cuota": 1,
            "cod_cuentas": 5,
            "numero_cuota": 1,
            "monto_cuota": Decimal("125.00"),
            "monto_pagado": Decimal("125.00"),
            "saldo_cuota": Decimal("0.00"),
            "fecha_vencimiento": date(2026, 12, 15),
            "fecha_pago": datetime(2026, 12, 1, 10, 30, 0),
            "estado": "Pagada",
        }
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    res_200 = client.get("/pagos/api/cuotas/5")
    assert res_200.status_code == 200
    data_200 = res_200.get_json()
    assert data_200["exito"] is True
    assert data_200["cuotas"][0]["fecha_vencimiento"] == "2026-12-15"
    assert data_200["cuotas"][0]["fecha_pago"] == "2026-12-01 10:30:00"

    # 404 cuando cuenta no existe
    mock_cursor.fetchone.return_value = None
    res_404 = client.get("/pagos/api/cuotas/999")
    assert res_404.status_code == 404

    # Error SQL dentro de obtener_cuotas_por_cuenta -> retorna None -> 404
    mock_cursor.execute.side_effect = Exception("Error SQL cuotas")
    assert client.get("/pagos/api/cuotas/5").status_code == 404

    # 500 ante excepción no controlada en controlador
    mocker.patch.object(Pagos, "obtener_cuotas_por_cuenta", side_effect=RuntimeError("Error inesperado"))
    res_500 = client.get("/pagos/api/cuotas/5")
    assert res_500.status_code == 500
    assert res_500.get_json()["exito"] is False


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: VISTA REGISTRAR PAGO (/pagos/registrar_pago)
# ==============================================================================

def test_integration_registrar_pago_vista_admin_y_cliente(app, mocker):
    """Integración: Carga vista registrar como admin (clientes reales BD seg) y como cliente."""
    mocker.patch.object(Ventas, "obtener_metodos_pago", return_value=[])
    mocker.patch.object(Ventas, "obtener_monedas", return_value=[])
    mocker.patch.object(Ventas, "obtener_moneda_digital", return_value=[])
    mocker.patch.object(Ventas, "obtener_bancos", return_value=[])
    mock_render = mocker.patch("controllers.pago_controller.render_template", return_value="Registrar Pago HTML")

    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()
    mock_cursor_seg.fetchall.return_value = [{"cedula_usuario": "V-1111", "nombre": "Ana", "apellido": "Ríos"}]
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = [{"cod_cuentas": 9}]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    # Caso 1: Admin (cod_rol=1) con tasa disponible y obtener_todos_clientes real
    mocker.patch.object(Tasa, "get_tasa", return_value={"valor": 36.5})

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-Admin"

    res_admin = client.get("/pagos/registrar_pago")
    assert res_admin.status_code == 200
    assert mock_render.call_args.kwargs["es_admin"] is True
    assert mock_render.call_args.kwargs["tasa_actual"] == 36.5
    assert len(mock_render.call_args.kwargs["clientes"]) == 1

    # Caso 2: Cliente (cod_rol=3) sin tasa registrada
    mocker.patch.object(Tasa, "get_tasa", return_value=None)
    with client.session_transaction() as sess:
        sess["cod_rol"] = 3
        sess["cedula_usuario"] = "V-Cliente"

    res_cli = client.get("/pagos/registrar_pago")
    assert res_cli.status_code == 200
    assert mock_render.call_args.kwargs["es_admin"] is False
    assert mock_render.call_args.kwargs["tasa_actual"] == 0
    assert mock_render.call_args.kwargs["deudas"] == [{"cod_cuentas": 9}]


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: PROCESAR PAGO (POST /pagos/procesar)
# ==============================================================================

def test_integration_procesar_pago_exitoso_admin_cuotas_parcial_y_break(app, monkeypatch, mocker):
    """Integración: POST /pagos/procesar cubre aplicación parcial, saldo<=0 (continue) y corte (break)."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 1, "estado": "Pendiente", "deuda": Decimal("300.00"), "cedula_cliente": "V-12345678"},
        {"nombre_moneda": "Dólar", "simbolo": "$"},
    ]
    mock_cursor.fetchall.return_value = [
        {"cod_cuota": 4, "numero_cuota": 1, "monto_cuota": Decimal("100.00"), "monto_pagado": Decimal("100.00")},  # saldo<=0 -> continue
        {"cod_cuota": 5, "numero_cuota": 2, "monto_cuota": Decimal("150.00"), "monto_pagado": Decimal("0.00")},    # parcial 100
        {"cod_cuota": 6, "numero_cuota": 3, "monto_cuota": Decimal("150.00"), "monto_pagado": Decimal("0.00")},    # restante<=0 -> break
    ]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[10, 20])
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear_multiple")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1
        sess["rol"] = 1
        sess["cedula_usuario"] = "V-Admin"

    response = client.post("/pagos/procesar", json={
        "cedula_cliente": "V-12345678",
        "cod_cuentas": 1,
        "cod_cuota": 5,
        "monto_pago": 100,
        "cod_moneda": 1,
        "cod_metodo": "2",
    })

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["success"] is True
    assert json_data["cod_pagos"] == 10
    assert json_data["saldo_restante"] == 200.0
    assert "Cuota #2" in json_data["message"]
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=1, cod_modulo=15)
    mock_conexion.commit.assert_called_once()
    mock_notif.assert_called_once()


def test_integration_procesar_pago_bolivares_bancario_digital_y_errores_modelo(app, monkeypatch, mocker):
    """Integración: Cubre conversión Bs, método bancario/digital, validaciones y excepciones en procesar_abono."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_validar = mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")
    mocker.patch.object(NotificacionManager, "crear_multiple", side_effect=Exception("Error notificaciones"))

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-Admin"

    # 1. Pago bancario en Bolívares con tasa y fallo de notificación
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("500.00"), "cedula_cliente": "V-Cli"},
        {"nombre_moneda": "Bolívar", "simbolo": "Bs"},
        {"valor": Decimal("50.00"), "fecha": date(2026, 12, 2)},
    ]
    mock_cursor.fetchall.return_value = []
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[11, 21])
    res_bs = client.post("/pagos/procesar", json={
        "cod_cuentas": 2, "monto_pago": 5000, "cod_moneda": 2,
        "cod_metodo": "3", "cod_banco": 1, "referencia": "B-100", "descripcion": "Pago Bs"
    })
    assert res_bs.status_code == 200
    assert res_bs.get_json()["saldo_restante"] == 400.0

    # 2. Cuenta no existe -> 400
    mock_cursor.fetchone.side_effect = [None]
    assert client.post("/pagos/procesar", json={"cod_cuentas": 999, "monto_pago": 10}).status_code == 400

    # 3. Cuenta no pendiente -> 400
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 2, "estado": "Pagado", "deuda": Decimal("0.00")}]
    assert client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 10}).status_code == 400

    # 4. Cuenta pendiente pero deuda <= 0 -> 400
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("0.00")}]
    assert client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 10}).status_code == 400

    # 5. Falla validación de negocio -> 400
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("200.00")}]
    mock_validar.return_value = {"status": False, "error": "Referencia requerida"}
    res_val = client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 10})
    assert res_val.status_code == 400
    assert res_val.get_json()["error"] == "Referencia requerida"
    mock_validar.return_value = {"status": True}

    # 6. Monto convertido <= 0 -> 400
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("200.00")},
        {"nombre_moneda": "Dólar", "simbolo": "$"},
    ]
    assert client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 0, "cod_moneda": 1, "cod_metodo": "2"}).status_code == 400

    # 7. Sobreabono -> 400
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("100.00")},
        {"nombre_moneda": "Dólar", "simbolo": "$"},
    ]
    res_sobre = client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 250, "cod_moneda": 1, "cod_metodo": "2"})
    assert res_sobre.status_code == 400
    assert "la deuda pendiente es $100.00 USD" in res_sobre.get_json()["error"]

    # 8. Digital sin cod_mon_digital -> rollback y 400
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("200.00")}]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[12, 22])
    res_dig_err = client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 50, "cod_metodo": "4"})
    assert res_dig_err.status_code == 400
    assert "plataforma digital" in res_dig_err.get_json()["error"]

    # 9. Digital válido (método '4' con cod_mon_digital) -> 200
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("200.00"), "cedula_cliente": "V-Cli"}]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[13, 23])
    res_dig_ok = client.post("/pagos/procesar", json={
        "cod_cuentas": 2, "monto_pago": 50, "cod_metodo": "4", "cod_mon_digital": 1, "referencia": "Z-100"
    })
    assert res_dig_ok.status_code == 200

    # 10. Bancario sin cod_banco -> rollback y 400
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("200.00")}]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[14, 24])
    res_ban_err = client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 50, "cod_metodo": "3"})
    assert res_ban_err.status_code == 400
    assert "banco" in res_ban_err.get_json()["error"]

    # 11. Método de pago no reconocido -> rollback y 400
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("200.00")}]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[15, 25])
    res_met_err = client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 50, "cod_metodo": "99"})
    assert res_met_err.status_code == 400
    assert "no reconocido" in res_met_err.get_json()["error"]

    # 12. Error al obtener conexión (conexion is None en except/finally)
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("BD apagada"))
    res_bd_off = client.post("/pagos/procesar", json={"cod_cuentas": 2, "monto_pago": 50, "cod_metodo": "2"})
    assert res_bd_off.status_code == 400
    assert "BD apagada" in res_bd_off.get_json()["error"]


def test_integration_procesar_pago_errores_400_401_y_500(app, monkeypatch, mocker):
    """Integración: JSON vacío (400), sin cédula en sesión (401), None (500) y excepción en controlador (500)."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario"
        sess["cod_rol"] = 1

    assert client.post("/pagos/procesar", json={}).status_code == 400
    assert client.post("/pagos/procesar", json={"cod_cuentas": 1, "monto_pago": 50}).status_code == 401

    with client.session_transaction() as sess:
        sess["cedula_usuario"] = "V-Admin"

    mocker.patch.object(Pagos, "procesar_abono", return_value=None)
    assert client.post("/pagos/procesar", json={"cod_cuentas": 1, "monto_pago": 50}).status_code == 500

    mocker.patch.object(Pagos, "procesar_abono", side_effect=RuntimeError("Fallo crítico"))
    res_exc = client.post("/pagos/procesar", json={"cod_cuentas": 1, "monto_pago": 50})
    assert res_exc.status_code == 500
    assert "Fallo crítico" in res_exc.get_json()["error"]


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: COMPROBANTE PDF (MODELO + CONTROLADOR REALES)
# ==============================================================================

def test_integration_factura_pdf_completo_y_errores(app, mocker):
    """Integración: GET /pagos/factura/<cod_pagos> ejecuta Pagos.obtener_datos_factura real y genera PDF."""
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
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-Admin"

    # 1. Pago no existe -> 404
    mock_cursor.fetchone.return_value = None
    assert client.get("/pagos/factura/999").status_code == 404

    # 2. Pago procesado bancario con cuotas aplicadas, cliente en BD, fechas date/datetime y non-latin-1
    pago_banco = {
        "cod_pagos": 10, "monto_abonado": Decimal("100.00"),
        "fecha_pago": datetime(2026, 12, 1, 14, 30), "referencia_pago": "REF-P",
        "estado_pago": "Procesado", "cod_cuentas": 1, "deuda_total": Decimal("500.00"),
        "saldo_pendiente": Decimal("200.00"), "estado_cuenta": "Pendiente",
        "cod_venta": 2, "tipo_venta": "credito", "cedula_cliente": "V-123",
        "placa": "ABC123", "precio": Decimal("500.00"), "anio": 2022, "color": "Azul",
        "marca": "Toyota", "modelo": "Yaris", "tipo_vehiculo": "Sedan",
        "tipo_pago": "abono", "descripcion": "Abono \u2014 Cuota 1",
        "nombre_metodo": "Pago Móvil", "nombre_moneda": "Bolívar", "simbolo": "Bs",
        "nombre_banco": "Banesco", "monto_banco": Decimal("5000.00"), "referencia_banco": "BM-1",
        "monto_digital": None, "referencia_digital": None,
    }
    mock_cursor.fetchone.side_effect = [pago_banco, {"total_pagado": Decimal("300.00")}]
    mock_cursor.fetchall.return_value = [
        {"numero_cuota": 1, "fecha_vencimiento": date(2026, 12, 1), "monto_cuota": Decimal("100.00"), "monto_aplicado": Decimal("100.00"), "estado": "Pagada"},
        {"numero_cuota": 2, "fecha_vencimiento": None, "monto_cuota": Decimal("100.00"), "monto_aplicado": Decimal("50.00"), "estado": "Parcial"},
        {"numero_cuota": 3, "fecha_vencimiento": "2027-02-01", "monto_cuota": Decimal("100.00"), "monto_aplicado": Decimal("0.00"), "estado": "Pendiente"},
    ]
    mock_cursor_seg.fetchone.return_value = {
        "cedula_usuario": "V-123", "nombre": "Ana", "apellido": "López",
        "telefono": "0414", "direccion": "Centro \u2014 Oeste", "correo": "ana@mail.com"
    }

    res_200 = client.get("/pagos/factura/10")
    assert res_200.status_code == 200
    assert res_200.headers["Content-Type"] == "application/pdf"
    assert res_200.data.startswith(b"%PDF")

    # 3. Pago anulado digital sin cuotas aplicadas, sin cliente en BD, fecha_pago string
    pago_anulado = {
        "cod_pagos": 11, "monto_abonado": Decimal("80.00"),
        "fecha_pago": "2026-12-01 10:00", "referencia_pago": None,
        "estado_pago": "Anulado", "cod_cuentas": 1, "deuda_total": Decimal("500.00"),
        "saldo_pendiente": Decimal("280.00"), "estado_cuenta": "Pendiente",
        "cod_venta": 2, "tipo_venta": "credito", "cedula_cliente": "V-000",
        "placa": "ABC123", "precio": Decimal("500.00"), "anio": 2022, "color": "Azul",
        "marca": "Toyota", "modelo": "Yaris", "tipo_vehiculo": "Sedan",
        "tipo_pago": "abono", "descripcion": "[ANULADO] Error",
        "nombre_metodo": "Zelle", "nombre_moneda": None, "simbolo": None,
        "nombre_digital": "Zelle", "simbolo_digital": "USD",
        "monto_banco": None, "referencia_banco": None,
        "monto_digital": Decimal("80.00"), "referencia_digital": "ZL-1",
    }
    mock_cursor.fetchone.side_effect = [pago_anulado, {"total_pagado": Decimal("220.00")}]
    mock_cursor.fetchall.return_value = []
    mock_cursor_seg.fetchone.return_value = None
    assert client.get("/pagos/factura/11").status_code == 200

    # 4. Pago efectivo (sin monto_banco ni monto_digital) y fecha_pago None
    pago_efectivo = dict(
        pago_anulado, estado_pago="Procesado", fecha_pago=None,
        monto_digital=None, referencia_digital=None
    )
    mock_cursor.fetchone.side_effect = [pago_efectivo, {"total_pagado": Decimal("300.00")}]
    mock_cursor.fetchall.return_value = []
    assert client.get("/pagos/factura/12").status_code == 200

    # 5. Excepción SQL en obtener_datos_factura -> 404
    mock_cursor.execute.side_effect = Exception("Error SQL factura")
    assert client.get("/pagos/factura/13").status_code == 404

    # 6. Excepción antes de abrir conexión -> 404 (cubre finally con None)
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert client.get("/pagos/factura/14").status_code == 404


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: ANULAR PAGO (POST /pagos/anular)
# ==============================================================================

def test_integration_anular_pago_casos_completos(app, monkeypatch, mocker):
    """Integración: POST /pagos/anular cubre éxito, ya anulado, no existe, sin código, error SQL y notif fail."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear_multiple")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-Admin"

    # 1. Sin cod_pagos
    assert client.post("/pagos/anular", data={"motivo": "Prueba"}).status_code == 302

    # 2. Éxito
    mock_cursor.fetchone.return_value = {
        "cod_pagos": 4, "cod_cuentas": 2, "monto_abonado": Decimal("150.00"),
        "estado": "Procesado", "deuda": Decimal("200.00"), "deuda_total": Decimal("500.00"),
        "cod_venta": 8, "cedula_cliente": "V-12345678"
    }
    res_ok = client.post("/pagos/anular", data={"cod_pagos": "4", "motivo": "Error en el monto"})
    assert res_ok.status_code == 302
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=4, cod_modulo=15)
    mock_conexion.commit.assert_called_once()
    mock_notif.assert_called_once()

    # 3. Éxito cuando falla NotificacionManager
    mock_notif.side_effect = Exception("Fallo notif")
    assert client.post("/pagos/anular", data={"cod_pagos": "4", "motivo": "Ajuste"}).status_code == 302

    # 4. Pago no encontrado -> False -> flash danger
    mock_notif.reset_mock()
    mock_notif.side_effect = None
    mock_cursor.fetchone.return_value = None
    assert client.post("/pagos/anular", data={"cod_pagos": "999"}).status_code == 302
    mock_notif.assert_not_called()

    # 5. Pago ya anulado -> False
    mock_cursor.fetchone.return_value = {"cod_pagos": 4, "estado": "Anulado"}
    assert client.post("/pagos/anular", data={"cod_pagos": "4"}).status_code == 302

    # 6. Error SQL -> rollback y False
    mock_cursor.execute.side_effect = Exception("Error SQL anular")
    assert client.post("/pagos/anular", data={"cod_pagos": "4"}).status_code == 302
    mock_conexion.rollback.assert_called_once()

    # 7. Error al abrir conexión -> False
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin BD"))
    assert client.post("/pagos/anular", data={"cod_pagos": "4"}).status_code == 302


def test_integration_anular_pago_sin_permiso(app, monkeypatch):
    """Integración: Bloquea POST /pagos/anular sin permiso p_eliminar."""
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Admin"
        sess["cod_rol"] = 2
        sess["cedula_usuario"] = "V-Admin"

    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    assert client.post("/pagos/anular", data={"cod_pagos": "4"}).status_code in (302, 401, 403)