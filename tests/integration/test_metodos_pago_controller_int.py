import pytest
from pathlib import Path
from flask import Flask, Blueprint
from mysql.connector import Error

from controllers.metodo import metodos_pago_bp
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
    app.register_blueprint(metodos_pago_bp)

    return app


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: GESTIÓN GET (/metodos-pago/gestion)
# ==============================================================================

def test_integration_gestion_metodos_get_autorizado_renderiza_datos(app, monkeypatch, mocker):
    """Integración: GET /metodos-pago/gestion consulta el modelo real y renderiza la plantilla."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = [
        {"cod_metodo": 1, "nombre_metodo": "Efectivo", "requiere_referencia": 0, "estado": "Activo"},
        {"cod_metodo": 2, "nombre_metodo": "Zelle", "requiere_referencia": 1, "estado": "Activo"},
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1

    response = client.get("/metodos-pago/gestion")

    assert response.status_code == 200
    assert b"Efectivo" in response.data
    assert b"Zelle" in response.data
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_integration_gestion_metodos_get_lista_vacia(app, monkeypatch, mocker):
    """Integración: GET /metodos-pago/gestion renderiza correctamente sin registros."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = []
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1

    response = client.get("/metodos-pago/gestion")
    assert response.status_code == 200


def test_integration_gestion_metodos_get_sin_sesion_o_sin_permiso(app, monkeypatch, mocker):
    """Integración: Bloquea GET /metodos-pago/gestion si falta sesión o permiso sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    client = app.test_client()

    res_sin_sesion = client.get("/metodos-pago/gestion")
    assert res_sin_sesion.status_code in (302, 401, 403)

    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    with client.session_transaction() as sess:
        sess["cod_rol"] = 2
    res_sin_permiso = client.get("/metodos-pago/gestion")
    assert res_sin_permiso.status_code in (302, 401, 403)

    espia_bd.assert_not_called()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: CREAR MÉTODO POST (/metodos-pago/gestion)
# ==============================================================================

def test_integration_gestion_metodos_post_creacion_exitosa(app, monkeypatch, mocker):
    """Integración: POST /metodos-pago/gestion ejecuta MetodoPago.guardar, bitácora y notificación."""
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

    data = {"nombre_metodo": "  Zelle Pay  ", "requiere_referencia": "1", "estado": "Activo"}
    response = client.post("/metodos-pago/gestion", data=data)

    assert response.status_code == 200
    assert response.get_json() == {"status": "success", "message": "Método de pago registrado con éxito"}
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO metodo_pago (nombre_metodo, requiere_referencia, estado) VALUES (%s, %s, %s)",
        ("Zelle Pay", "1", "Activo"),
    )
    mock_conexion.commit.assert_called_once()
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=1, cod_modulo=29)
    mock_notif.assert_called_once()
    assert mock_notif.call_args.kwargs["titulo"] == "Nuevo Método de Pago"


def test_integration_gestion_metodos_post_valores_por_defecto(app, monkeypatch, mocker):
    """Integración: Si se omiten requiere_referencia y estado, usa 0 y 'Activo' por defecto."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")
    mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/metodos-pago/gestion", data={"nombre_metodo": "Efectivo"})

    assert response.status_code == 200
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO metodo_pago (nombre_metodo, requiere_referencia, estado) VALUES (%s, %s, %s)",
        ("Efectivo", 0, "Activo"),
    )


@pytest.mark.parametrize("payload", [
    {"nombre_metodo": ""},
    {"nombre_metodo": " "},
    {"nombre_metodo": "X"},
    {"nombre_metodo": "M" * 51},
])
def test_integration_gestion_metodos_post_error_validacion_modelo(app, monkeypatch, mocker, payload):
    """Integración: Validación fallida en MetodoPago.guardar retorna HTTP 400 sin abrir BD ni notificar."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/metodos-pago/gestion", data=payload)

    assert response.status_code == 400
    json_data = response.get_json()
    assert json_data["status"] == "error"
    assert len(json_data["message"]) > 0
    espia_bd.assert_not_called()
    mock_notif.assert_not_called()


def test_integration_gestion_metodos_post_duplicado_mysql_1062(app, monkeypatch, mocker):
    """Integración: Error MySQL 1062 al registrar retorna HTTP 400 y sin notificar."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Duplicate entry", errno=1062)
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/metodos-pago/gestion", data={"nombre_metodo": "Zelle", "requiere_referencia": "1"})

    assert response.status_code == 400
    json_data = response.get_json()
    assert json_data["status"] == "error"
    assert "ya se encuentra registrado" in json_data["message"]
    mock_conexion.commit.assert_not_called()
    mock_notif.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_integration_gestion_metodos_post_sin_permiso(app, monkeypatch, mocker):
    """Integración: Rechaza POST /metodos-pago/gestion sin permiso p_crear sin tocar BD."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 2

    response = client.post("/metodos-pago/gestion", data={"nombre_metodo": "Zelle"})

    assert response.status_code in (302, 401, 403)
    espia_bd.assert_not_called()
    mock_notif.assert_not_called()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: EDITAR Y ELIMINAR MÉTODO
# ==============================================================================

def test_integration_editar_metodo_exitoso_y_errores(app, monkeypatch, mocker):
    """Integración: POST /metodos-pago/editar/3 actualiza y maneja errores con HTTP 400."""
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

    res_ok = client.post(
        "/metodos-pago/editar/3",
        data={"nombre_metodo": "  Pago Móvil  ", "requiere_referencia": "1", "estado": "Activo"},
    )
    assert res_ok.status_code == 200
    assert res_ok.get_json() == {"status": "success", "message": "Método actualizado correctamente"}
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=3, cod_modulo=29)
    mock_notif.assert_called_once()

    res_err = client.post("/metodos-pago/editar/3", data={"nombre_metodo": "X", "estado": "Activo"})
    assert res_err.status_code == 400
    assert res_err.get_json()["status"] == "error"


def test_integration_eliminar_metodo_exitoso(app, monkeypatch, mocker):
    """Integración: POST /metodos-pago/eliminar/<id> desactiva, registra bitácora y notifica."""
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

    res = client.post("/metodos-pago/eliminar/4")
    assert res.status_code == 200
    assert res.get_json() == {"status": "success", "message": "Método desactivado correctamente"}
    mock_cursor.execute.assert_called_once_with(
        "UPDATE metodo_pago SET estado = 'Inactivo' WHERE cod_metodo = %s",
        (4,),
    )
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=4, cod_modulo=29)
    mock_notif.assert_called_once()
    assert "#4" in mock_notif.call_args.kwargs["mensaje"]
