import pytest
from pathlib import Path
from flask import Flask, Blueprint
from mysql.connector import Error

from controllers.bancos import bancos_bp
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
    app.register_blueprint(bancos_bp)

    return app


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: RUTA GESTIÓN GET (/bancos/gestion)
# ==============================================================================

def test_integration_gestion_bancos_get_autorizado_renderiza_datos(app, monkeypatch, mocker):
    """Integración: GET /bancos/gestion consulta el modelo real y renderiza los bancos en la plantilla."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = [
        {"cod_banco": 1, "nombre_banco": "Banesco", "estado": "Activo"},
        {"cod_banco": 2, "nombre_banco": "Mercantil", "estado": "Inactivo"},
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1

    response = client.get("/bancos/gestion")

    assert response.status_code == 200
    assert b"Banesco" in response.data
    assert b"Mercantil" in response.data
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_integration_gestion_bancos_get_lista_vacia(app, monkeypatch, mocker):
    """Integración: GET /bancos/gestion renderiza correctamente cuando no existen bancos."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = []
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1

    response = client.get("/bancos/gestion")
    assert response.status_code == 200


def test_integration_gestion_bancos_get_sin_sesion_o_sin_permiso(app, monkeypatch, mocker):
    """Integración: Bloquea GET /bancos/gestion si falta sesión o permiso sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    client = app.test_client()

    res_sin_sesion = client.get("/bancos/gestion")
    assert res_sin_sesion.status_code in (302, 401, 403)

    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    with client.session_transaction() as sess:
        sess["cod_rol"] = 2
    res_sin_permiso = client.get("/bancos/gestion")
    assert res_sin_permiso.status_code in (302, 401, 403)

    espia_bd.assert_not_called()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: RUTA GESTIÓN POST (/bancos/gestion)
# ==============================================================================

def test_integration_gestion_bancos_post_creacion_exitosa(app, monkeypatch, mocker):
    """Integración: POST /bancos/gestion ejecuta Banco.guardar real, bitácora y notificación."""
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

    data = {"nombre_banco": "  Banco de Venezuela  ", "estado": "Activo"}
    response = client.post("/bancos/gestion", data=data)

    assert response.status_code == 200
    assert response.get_json() == {
        "status": "success",
        "message": "Banco registrado con éxito",
    }

    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO banco (nombre_banco, estado) VALUES (%s, %s)",
        ("Banco de Venezuela", "Activo"),
    )
    mock_conexion.commit.assert_called_once()
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=1, cod_modulo=30)
    mock_notif.assert_called_once()
    assert mock_notif.call_args.kwargs["titulo"] == "Nuevo Banco"
    assert mock_notif.call_args.kwargs["roles"] == [1, 2]
    assert mock_notif.call_args.kwargs["modulo"] == "configuracion"


def test_integration_gestion_bancos_post_estado_por_defecto_activo(app, monkeypatch, mocker):
    """Integración: Si no se envía 'estado' en el formulario, el controlador asigna 'Activo'."""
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

    response = client.post("/bancos/gestion", data={"nombre_banco": "BNC"})

    assert response.status_code == 200
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO banco (nombre_banco, estado) VALUES (%s, %s)",
        ("BNC", "Activo"),
    )


@pytest.mark.parametrize("nombre_invalido", ["", " ", "A", "B" * 51])
def test_integration_gestion_bancos_post_error_validacion_modelo(app, monkeypatch, mocker, nombre_invalido):
    """Integración: Validación fallida en Banco.guardar retorna HTTP 400 sin abrir BD ni notificar."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/bancos/gestion", data={"nombre_banco": nombre_invalido})

    assert response.status_code == 400
    json_data = response.get_json()
    assert json_data["status"] == "error"
    assert len(json_data["message"]) > 0
    espia_bd.assert_not_called()
    mock_notif.assert_not_called()


def test_integration_gestion_bancos_post_duplicado_mysql_1062(app, monkeypatch, mocker):
    """Integración: Error MySQL 1062 en modelo retorna HTTP 400 y no dispara notificación."""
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

    response = client.post("/bancos/gestion", data={"nombre_banco": "Banesco", "estado": "Activo"})

    assert response.status_code == 400
    json_data = response.get_json()
    assert json_data["status"] == "error"
    assert "ya se encuentra registrado" in json_data["message"]
    mock_conexion.commit.assert_not_called()
    mock_notif.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_integration_gestion_bancos_post_error_bd_retorna_400(app, monkeypatch, mocker):
    """Integración: Excepción al conectar o ejecutar en BD retorna HTTP 400 sin notificar."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Error(msg="Sin conexión", errno=2002))
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/bancos/gestion", data={"nombre_banco": "Banesco", "estado": "Activo"})

    assert response.status_code == 400
    assert response.get_json()["status"] == "error"
    mock_notif.assert_not_called()


def test_integration_gestion_bancos_post_sin_permiso(app, monkeypatch, mocker):
    """Integración: Rechaza POST /bancos/gestion sin permiso p_crear sin tocar BD."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: False)
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 2

    response = client.post("/bancos/gestion", data={"nombre_banco": "Banesco"})

    assert response.status_code in (302, 401, 403)
    espia_bd.assert_not_called()
    mock_notif.assert_not_called()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: EDITAR Y ELIMINAR BANCO
# ==============================================================================

def test_integration_editar_banco_exitoso_y_errores(app, monkeypatch, mocker):
    """Integración: POST /bancos/editar/<id> actualiza correctamente y retorna 400 ante error."""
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

    response = client.post("/bancos/editar/2", data={"nombre_banco": "  Mercantil Nuevo  ", "estado": "Activo"})
    assert response.status_code == 200
    assert response.get_json() == {"status": "success", "message": "Banco actualizado correctamente"}
    mock_cursor.execute.assert_called_once_with(
        "UPDATE banco SET nombre_banco=%s, estado=%s WHERE cod_banco=%s",
        ("Mercantil Nuevo", "Activo", 2),
    )
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=3, cod_modulo=30)
    mock_notif.assert_called_once()

    res_err = client.post("/bancos/editar/2", data={"nombre_banco": "A", "estado": "Activo"})
    assert res_err.status_code == 400
    assert res_err.get_json()["status"] == "error"


def test_integration_eliminar_banco_exitoso(app, monkeypatch, mocker):
    """Integración: POST /bancos/eliminar/<id> desactiva el banco, registra bitácora y notifica."""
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

    response = client.post("/bancos/eliminar/5")
    assert response.status_code == 200
    assert response.get_json() == {"status": "success", "message": "Banco desactivado correctamente"}
    mock_cursor.execute.assert_called_once_with(
        "UPDATE banco SET estado = 'Inactivo' WHERE cod_banco = %s",
        (5,),
    )
    mock_bitacora.assert_called_once_with("V-12345678", cod_accion=4, cod_modulo=30)
    mock_notif.assert_called_once()
    assert "#5" in mock_notif.call_args.kwargs["mensaje"]
