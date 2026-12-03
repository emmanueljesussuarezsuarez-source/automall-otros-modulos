import pytest
from flask import Flask, session
from flask import Blueprint
from pathlib import Path
from controllers.bancos import bancos_bp 
from models.modulos import Modulo
from models.acciones import Accion
from utils import permisos as permisos_utils
from utils.notificaciones_manager import NotificacionManager
from controllers.configuracion_controller import config_bp

@pytest.fixture
def app():
    
    BASE_DIR = Path(__file__).resolve().parents[2]

    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates")
    )

    app.secret_key = "clave-solo-para-pruebas"
    app.config["TESTING"] = True

    # Ruta principal
    @app.route("/")
    def index():
        return "Inicio"

    # Endpoint de autenticación requerido por base.html
    auth_bp = Blueprint("auth", __name__)

    @auth_bp.route("/login")
    def login():
        return "Login"

    # Endpoint de usuarios requerido por base.html
    user_bp = Blueprint("user", __name__)

    @user_bp.route("/registro")
    def registro():
        return "Registro"

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)

    # Registrar controlador de configuración
    app.register_blueprint(config_bp)

    return app

# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: GESTIÓN PRINCIPAL (GET)
# ==============================================================================

def test_integration_gestion_configuracion_get(app, monkeypatch, mocker):
    """Integración: Verifica carga de la vista principal de configuración con permisos."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mocker.patch.object(Modulo, "obtener_todos", return_value=[])
    mocker.patch.object(Accion, "obtener_todas", return_value=[])

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1

    response = client.get("/configuracion/modulos-acciones")
    assert response.status_code == 200


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: CREAR MÓDULO (CON VALIDACIÓN DE ARCHIVOS FÍSICOS)
# ==============================================================================

def test_integration_crear_modulo_falla_si_faltan_archivos(app, monkeypatch, mocker):
    """Integración: Valida que el controlador rechace la creación si no existen los archivos .py en disco."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    
    mocker.patch("os.path.exists", return_value=False)

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1

    response = client.post("/modulos/crear", data={"nombre_modulo": "Inventario", "estatus": 1})

    assert response.status_code == 400
    json_data = response.get_json()
    assert json_data["status"] == "error"
    assert "Faltan los siguientes archivos físicos" in json_data["message"]


def test_integration_crear_modulo_exitoso(app, monkeypatch, mocker):
    """Integración: Verifica la creación de módulo exitosa cuando los archivos sí existen."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    
    mocker.patch("os.path.exists", return_value=True)
    mock_guardar = mocker.patch.object(Modulo, "guardar", return_value=True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/modulos/crear", data={"nombre_modulo": "Inventario", "estatus": 1})

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Módulo registrado con éxito"

    mock_guardar.assert_called_once_with("Inventario", "1", "V-12345678")
    mock_notif.assert_called_once()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: CREAR ACCIÓN
# ==============================================================================

def test_integration_crear_accion_exitoso(app, monkeypatch, mocker):
    """Integración: Verifica el flujo completo POST para registrar una nueva acción."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_guardar = mocker.patch.object(Accion, "guardar", return_value=True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/acciones/crear", data={"nom_accion": "p_exportar", "estatus": 1})

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Acción registrada con éxito"

    mock_guardar.assert_called_once_with("p_exportar", "1", "V-12345678")
    mock_notif.assert_called_once()


# ==============================================================================
# PRUEBAS DE INTEGRACIÓN: ELIMINAR / DESACTIVAR MÓDULO Y ACCIÓN
# ==============================================================================

def test_integration_eliminar_modulo_exitoso(app, monkeypatch, mocker):
    """Integración: Verifica la desactivación de un módulo."""
    monkeypatch.setattr(permisos_utils.Permiso, "verificar_acceso", lambda *args: True)
    mock_eliminar = mocker.patch.object(Modulo, "eliminar", return_value=True)
    mock_notif = mocker.patch.object(NotificacionManager, "crear")

    client = app.test_client()
    with client.session_transaction() as sess:
        sess["cod_rol"] = 1
        sess["cedula_usuario"] = "V-12345678"

    response = client.post("/modulos/eliminar/3")

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    mock_eliminar.assert_called_once_with(3, "V-12345678")
    mock_notif.assert_called_once()