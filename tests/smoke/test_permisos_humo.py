import pytest
from unittest.mock import patch
from flask import Flask
from controllers.permisos_controller import permisos_bp


@pytest.fixture
def app():
    """Configura la aplicación Flask para entorno de pruebas."""
    app = Flask(__name__)
    app.config['TESTING'] = True
    app.config['SECRET_KEY'] = 'clave_secreta_de_prueba'

    app.register_blueprint(permisos_bp)
    return app


@pytest.fixture
def client(app):
    """Cliente de pruebas para realizar peticiones HTTP simuladas."""
    return app.test_client()


def iniciar_sesion_superusuario(client):
    """Carga los datos de sesión exigidos por el controlador y @requiere_superusuario."""
    with client.session_transaction() as sess:
        sess['cedula_usuario'] = 12345678
        sess['cod_rol'] = 1


@patch('controllers.permisos_controller.render_template', return_value="OK")
@patch('controllers.permisos_controller.Permiso')
def test_gestionar_permisos_get_sin_rol(mock_permiso, mock_render, client):
    """Prueba de humo para cargar la vista GET de gestión de permisos sin un rol seleccionado."""
    roles_fake = [
        {"cod_rol": 1, "nombre_rol": "Administrador"},
        {"cod_rol": 2, "nombre_rol": "Supervisor"}
    ]
    mock_permiso.obtener_roles.return_value = roles_fake

    iniciar_sesion_superusuario(client)
    response = client.get('/gestionar')

    assert response.status_code == 200
    mock_permiso.obtener_roles.assert_called_once()
    mock_permiso.obtener_modulos_activos.assert_not_called()
    mock_render.assert_called_once_with(
        'permisos/gestionar.html',
        roles=roles_fake,
        modulos=[],
        acciones=[],
        permisos_asignados=[],
        id_rol_seleccionado=None
    )


@patch('controllers.permisos_controller.render_template', return_value="OK")
@patch('controllers.permisos_controller.Permiso')
def test_gestionar_permisos_get_con_rol(mock_permiso, mock_render, client):
    """Prueba de humo para cargar la vista GET cuando ya viene un rol seleccionado por parámetro URL."""
    roles_fake = [{"cod_rol": 1, "nombre_rol": "Administrador"}]
    modulos_fake = [{"id": 1, "nombre": "Bancos"}]
    acciones_fake = [{"id": 1, "nombre": "p_crear"}]
    asignados_fake = ["1-1"]

    mock_permiso.obtener_roles.return_value = roles_fake
    mock_permiso.obtener_modulos_activos.return_value = modulos_fake
    mock_permiso.obtener_acciones_activas.return_value = acciones_fake
    mock_permiso.obtener_permisos_asignados_rol.return_value = asignados_fake

    iniciar_sesion_superusuario(client)
    response = client.get('/gestionar?cod_rol=1')

    assert response.status_code == 200
    mock_permiso.obtener_roles.assert_called_once()
    mock_permiso.obtener_modulos_activos.assert_called_once()
    mock_permiso.obtener_acciones_activas.assert_called_once()
    mock_permiso.obtener_permisos_asignados_rol.assert_called_once_with(1)
    mock_render.assert_called_once_with(
        'permisos/gestionar.html',
        roles=roles_fake,
        modulos=modulos_fake,
        acciones=acciones_fake,
        permisos_asignados=asignados_fake,
        id_rol_seleccionado=1
    )


@patch('controllers.permisos_controller.render_template', return_value="OK")
@patch('controllers.permisos_controller.NotificacionManager')
@patch('controllers.permisos_controller.Permiso')
def test_gestionar_permisos_post_exitoso(mock_permiso, mock_notificacion, mock_render, client):
    """Prueba de humo para la sincronización exitosa de la matriz de permisos (POST)."""
    mock_permiso.sincronizar_permisos.return_value = {"status": True}

    iniciar_sesion_superusuario(client)

    response = client.post('/gestionar', data={
        'id_rol_actual': '2',
        'permisos_activos': ['1-1', '1-2']
    }, follow_redirects=True)

    assert response.status_code == 200
    mock_permiso.sincronizar_permisos.assert_called_once_with('2', ['1-1', '1-2'], 12345678)
    mock_notificacion.crear.assert_called_once()


@patch('controllers.permisos_controller.render_template', return_value="OK")
@patch('controllers.permisos_controller.NotificacionManager')
@patch('controllers.permisos_controller.Permiso')
def test_gestionar_permisos_post_con_error(mock_permiso, mock_notificacion, mock_render, client):
    """Prueba de humo para validar el manejo de errores cuando la sincronización de permisos falla."""
    mock_permiso.sincronizar_permisos.return_value = {
        "status": False,
        "error": "Error interno de base de datos"
    }

    iniciar_sesion_superusuario(client)

    response = client.post('/gestionar', data={
        'id_rol_actual': '2',
        'permisos_activos': []
    }, follow_redirects=True)

    assert response.status_code == 200
    mock_permiso.sincronizar_permisos.assert_called_once_with('2', [], 12345678)
    mock_notificacion.crear.assert_not_called()