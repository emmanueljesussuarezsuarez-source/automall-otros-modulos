import pytest
from flask import Flask, session
from pathlib import Path
from flask import Blueprint
from controllers.rolcontroller import roles_bp
from models.rol import Rol
from utils import permisos as permisos_utils
from utils.notificaciones_manager import NotificacionManager

@pytest.fixture
def app():

    BASE_DIR = Path(__file__).resolve().parents[2]

    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates")
    )

    app.secret_key = "clave-solo-para-pruebas"
    app.config["TESTING"] = True

    # Simular la función de permisos utilizada por base.html
    app.jinja_env.globals["tiene_permiso"] = lambda modulo, permiso: True

    @app.route("/")
    def index():
        return "Inicio"

    auth_bp = Blueprint("auth", __name__)

    @auth_bp.route("/login")
    def login():
        return "Login"

    app.register_blueprint(auth_bp)
    app.register_blueprint(roles_bp)

    return app
# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: VISTA GESTIÓN (GET)
# ==============================================================================


def test_integration_gestion_roles_get_autorizado(app, monkeypatch):
    """Integración: Verifica que un usuario con permisos pueda acceder a la vista GET de roles."""

    monkeypatch.setattr(
        permisos_utils.Permiso,
        "verificar_acceso",
        lambda *args: True
    )

    monkeypatch.setattr(
        Rol,
        "obtener_todos",
        lambda: [{"cod_rol": 1, "nombre_rol": "Administrador"}]
    )

    # Evitamos cargar base.html y sus menús, que no forman parte de esta prueba.
    monkeypatch.setattr(
        "controllers.rolcontroller.render_template",
        lambda plantilla, **contexto: "Roles HTML"
    )

    client = app.test_client()

    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1

    response = client.get("/roles/gestion")

    assert response.status_code == 200
    assert response.data == b"Roles HTML"



# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: CREAR ROL (POST)
# ==============================================================================

def test_integration_gestion_roles_post_creacion_exitosa(app, monkeypatch, mocker):
    """Integración: Verifica el flujo completo POST para registrar un rol, modelo y notificación."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_guardar = mocker.patch.object(Rol, "guardar", return_value=True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    data = {"nombre_rol": "Vendedor", "descripcion_rol": "Atención al cliente", "estatus": 1}
    response = client.post("/roles/gestion", data=data)

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Rol registrado con éxito"

    mock_guardar.assert_called_once_with(
    "Vendedor", "Atención al cliente", "1", "V-12345678")
    mock_notif.assert_called_once()


def test_integration_gestion_roles_post_error_validacion(app, monkeypatch, mocker):
    """Integración: Valida la respuesta HTTP 400 cuando el modelo rechaza los datos por validación."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mocker.patch.object(Rol, "guardar", side_effect=Exception("Validación: El nombre del rol debe tener al menos 2 caracteres."))

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/roles/gestion", data={"nombre_rol": "A"})

    assert response.status_code == 400
    json_data = response.get_json()
    assert json_data["status"] == "error"
    assert "Validación" in json_data["message"]


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: EDITAR ROL (POST)
# ==============================================================================

def test_integration_editar_rol_exitoso(app, monkeypatch, mocker):
    """Integración: Verifica el flujo POST para actualizar un rol mediante su ID."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_actualizar = mocker.patch.object(Rol, "actualizar", return_value=True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/roles/editar/3", data={"nombre_rol": "Supervisor Actualizado", "descripcion_rol": "Nueva desc", "estatus": 1})

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Rol actualizado correctamente"

    mock_actualizar.assert_called_once_with(
    3, "Supervisor Actualizado", "Nueva desc", "1", "V-12345678")
    mock_notif.assert_called_once()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: ELIMINAR ROL (POST)
# ==============================================================================

def test_integration_eliminar_rol_exitoso(app, monkeypatch, mocker):
    """Integración: Verifica la petición POST para desactivar un rol y registrar su notificación."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_eliminar = mocker.patch.object(Rol, "eliminar", return_value=True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["usuario_nombre"] = "Usuario de prueba"
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/roles/eliminar/3")

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Rol desactivado/eliminado correctamente"

    mock_eliminar.assert_called_once_with(3, "V-12345678")
    mock_notif.assert_called_once()