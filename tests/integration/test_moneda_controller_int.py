import pytest
from pathlib import Path
from flask import Flask, Blueprint
from mysql.connector import Error

from controllers.monedas import moneda_bp
from models.db import ConexionBD
from models.bitacora import Bitacora
from utils import permisos as permisos_utils
from utils.notificaciones_manager import NotificacionManager


@pytest.fixture
def app():
    BASE_DIR = Path(__file__).resolve().parents[2]

    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
    )
    app.secret_key = "clave-solo-para-pruebas"
    app.config["TESTING"] = True

    @app.route("/")
    def index():
        return "Inicio"

    auth_bp = Blueprint("auth", __name__)
    user_bp = Blueprint("user", __name__)

    @auth_bp.route("/login")
    def login():
        return "Login"

    @user_bp.route("/registro")
    def registro():
        return "Registro"

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(moneda_bp)

    return app


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: VISTA PRINCIPAL GESTIÓN GET (/monedas/gestion)
# ==============================================================================

def test_integration_gestion_monedas_get_con_datos(app, monkeypatch, mocker):
    """Integración: GET /monedas/gestion consulta ambos listados reales y renderiza la vista."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.side_effect = [
        [{"cod_moneda": 1, "nombre_moneda": "Dólar", "simbolo": "$", "estado": "Activo"}],
        [{"cod_mon_digital": 1, "nombre_digital": "Bitcoin", "simbolo_digital": "BTC", "estado": 1}],
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1

    response = client.get("/monedas/gestion")

    assert response.status_code == 200
    assert b"Bitcoin" in response.data
    assert mock_cursor.close.call_count == 2
    assert mock_conexion.close.call_count == 2


def test_integration_gestion_monedas_get_vacio_y_sin_permiso(app, monkeypatch, mocker):
    """Integración: Soporta listas vacías y bloquea acceso si falta sesión o permiso p_leer."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.side_effect = [[], []]
    mock_conexion.cursor.return_value = mock_cursor
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()

    res_sin_sesion = client.get("/monedas/gestion")
    assert res_sin_sesion.status_code in (302, 401, 403)
    espia_bd.assert_not_called()

    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    with client.session_transaction() as sess:
        sess["cod_rol"] = 2
    res_ok = client.get("/monedas/gestion")
    assert res_ok.status_code == 200

    espia_bd.reset_mock()
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    res_denegado = client.get("/monedas/gestion")
    assert res_denegado.status_code in (302, 401, 403)
    espia_bd.assert_not_called()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: MONEDA TRADICIONAL (CREAR, EDITAR, ELIMINAR)
# ==============================================================================

def test_integration_crear_moneda_exitoso(app, monkeypatch, mocker):
    """Integración: POST /monedas/crear ejecuta Moneda.guardar real, bitácora y notificación."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = (3,)
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/monedas/crear", data={"nombre_moneda": "  Peso  ", "simbolo": " $ ", "estado": "Activo"})

    assert response.status_code == 200
    assert response.get_json() == {"status": "success", "message": "Moneda registrada correctamente."}
    _, params_insert = mock_cursor.execute.call_args_list[1][0]
    assert params_insert == (3, "Peso", "$", "Activo")
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=1, cod_modulo=31)
    mock_conexion.commit.assert_called_once()
    mock_notif.assert_called_once()
    assert mock_notif.call_args.kwargs["titulo"] == "Nueva Moneda"


def test_integration_crear_moneda_errores_validacion_y_duplicado_1062(app, monkeypatch, mocker):
    """Integración: Error de validación y MySQL 1062 al crear moneda retornan HTTP 400 sin notificar."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    res_val = client.post("/monedas/crear", data={"nombre_moneda": "P", "simbolo": "$", "estado": "Activo"})
    assert res_val.status_code == 400
    assert res_val.get_json()["status"] == "error"
    espia_bd.assert_not_called()

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = (2,)
    mock_cursor.execute.side_effect = [None, Error(msg="Duplicate entry", errno=1062)]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    res_dup = client.post("/monedas/crear", data={"nombre_moneda": "Dólar", "simbolo": "$", "estado": "Activo"})
    assert res_dup.status_code == 400
    assert "ya se encuentra registrada" in res_dup.get_json()["message"]
    mock_conexion.rollback.assert_called_once()
    mock_notif.assert_not_called()


def test_integration_editar_moneda_exitoso(app, monkeypatch, mocker):
    """Integración: POST /monedas/editar/1 ejecuta Moneda.actualizar real, bitácora y notificación."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.rowcount = 1
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/monedas/editar/1", data={"nombre_moneda": "Dólar", "simbolo": "$", "estado": "Activo"})

    assert response.status_code == 200
    assert response.get_json() == {"status": "success", "message": "Moneda actualizada correctamente."}
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=3, cod_modulo=31)
    mock_conexion.commit.assert_called_once()
    mock_notif.assert_called_once()
    assert mock_notif.call_args.kwargs["titulo"] == "Moneda Actualizada"


def test_integration_editar_moneda_no_existe_duplicada_y_error_validacion(app, monkeypatch, mocker):
    """Integración: Editar moneda inexistente, duplicada o con estado inválido retorna HTTP 400."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    res_val = client.post("/monedas/editar/1", data={"nombre_moneda": "Dólar", "simbolo": "$", "estado": "Malo"})
    assert res_val.status_code == 400
    espia_bd.assert_not_called()

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.rowcount = 0
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    res_inexistente = client.post("/monedas/editar/99", data={"nombre_moneda": "Dólar", "simbolo": "$", "estado": "Activo"})
    assert res_inexistente.status_code == 400
    assert "no existe" in res_inexistente.get_json()["message"]
    mock_conexion.rollback.assert_called_once()
    mock_notif.assert_not_called()

    mock_conexion.reset_mock()
    mock_cursor.execute.side_effect = Error(msg="Duplicate", errno=1062)
    res_dup = client.post("/monedas/editar/1", data={"nombre_moneda": "Euro", "simbolo": "€", "estado": "Activo"})
    assert res_dup.status_code == 400
    assert "ya existe" in res_dup.get_json()["message"]
    mock_conexion.rollback.assert_called_once()
    mock_notif.assert_not_called()


def test_integration_eliminar_moneda_exitoso_y_no_existente(app, monkeypatch, mocker):
    """Integración: POST /monedas/eliminar/<id> desactiva o retorna HTTP 400 si no existe."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    mock_cursor.rowcount = 1
    res_ok = client.post("/monedas/eliminar/1")
    assert res_ok.status_code == 200
    assert res_ok.get_json() == {"status": "success", "message": "Moneda desactivada correctamente."}
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=4, cod_modulo=31)
    mock_notif.assert_called_once()
    assert mock_notif.call_args.kwargs["titulo"] == "Moneda Desactivada"

    mock_notif.reset_mock()
    mock_conexion.reset_mock()
    mock_cursor.rowcount = 0
    res_fail = client.post("/monedas/eliminar/999")
    assert res_fail.status_code == 400
    assert "no existe" in res_fail.get_json()["message"]
    mock_conexion.rollback.assert_called_once()
    mock_notif.assert_not_called()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: MONEDA DIGITAL (CREAR, EDITAR, ELIMINAR)
# ==============================================================================

def test_integration_moneda_digital_crud_y_errores(app, monkeypatch, mocker):
    """Integración: Flujo completo de crear, editar y eliminar moneda digital."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = (2,)
    mock_cursor.rowcount = 1
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    res_crear = client.post(
        "/monedas-digitales/crear",
        data={"nombre_digital": "  Ethereum  ", "simbolo_digital": "ETH", "estado_digital": "1"},
    )
    assert res_crear.status_code == 200
    _, params_insert = mock_cursor.execute.call_args_list[1][0]
    assert params_insert == (2, "Ethereum", "ETH", 1)

    res_edit = client.post(
        "/monedas-digitales/editar/2",
        data={"nombre_digital": "Bitcoin", "simbolo_digital": "BTC", "estado_digital": "1"},
    )
    assert res_edit.status_code == 200

    res_del = client.post("/monedas-digitales/eliminar/2")
    assert res_del.status_code == 200
    assert mock_bitacora.call_count == 3
    assert mock_notif.call_count == 3

    res_bad_int = client.post(
        "/monedas-digitales/crear",
        data={"nombre_digital": "Tether", "simbolo_digital": "USDT", "estado_digital": "abc"},
    )
    assert res_bad_int.status_code == 400

    mock_cursor.rowcount = 0
    res_no_exist = client.post("/monedas-digitales/eliminar/999")
    assert res_no_exist.status_code == 400
    assert "no existe" in res_no_exist.get_json()["message"]
