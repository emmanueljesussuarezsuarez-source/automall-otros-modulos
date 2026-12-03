import pytest
from unittest.mock import patch
from flask import Flask
from controllers.rolcontroller import roles_bp


@pytest.fixture
def app():
    """Configura la aplicación Flask para entorno de pruebas."""
    app = Flask(__name__)
    app.config['TESTING'] = True
    app.config['SECRET_KEY'] = 'clave_secreta_de_prueba'

    app.register_blueprint(roles_bp)
    return app


@pytest.fixture
def client(app):
    """Cliente de pruebas para realizar peticiones HTTP simuladas."""
    return app.test_client()


@pytest.fixture(autouse=True)
def mock_permisos():
    """Simula que el rol en sesión siempre tiene permiso sin consultar la BD."""
    with patch('utils.permisos.Permiso.verificar_acceso', return_value=True) as mock:
        yield mock


def iniciar_sesion_test(client):
    """Carga los datos mínimos de sesión exigidos por el controlador y el decorador."""
    with client.session_transaction() as sess:
        sess['cedula_usuario'] = 12345678
        sess['cod_rol'] = 1


@patch('controllers.rolcontroller.render_template', return_value="OK")
@patch('controllers.rolcontroller.Rol')
def test_gestion_roles_get(mock_rol, mock_render, client):
    """Prueba de humo para verificar la carga de la vista GET de gestión de roles."""
    roles_fake = [
        {"id": 1, "nombre_rol": "Administrador", "descripcion_rol": "Acceso total", "estatus": 1},
        {"id": 2, "nombre_rol": "Supervisor", "descripcion_rol": "Acceso operativo", "estatus": 1}
    ]
    mock_rol.obtener_todos.return_value = roles_fake

    iniciar_sesion_test(client)
    response = client.get('/roles/gestion')

    assert response.status_code == 200
    mock_rol.obtener_todos.assert_called_once()
    mock_render.assert_called_once_with('permisos/roles_gestion.html', roles=roles_fake)


@patch('controllers.rolcontroller.NotificacionManager')
@patch('controllers.rolcontroller.Rol')
def test_gestion_roles_post_crear(mock_rol, mock_notificacion, client):
    """Prueba de humo para el registro exitoso de un nuevo rol vía POST."""
    iniciar_sesion_test(client)

    response = client.post('/roles/gestion', data={
        'nombre_rol': 'Auditor',
        'descripcion_rol': 'Rol para revisión de registros',
        'estatus': 1
    })

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Rol registrado con éxito"

    mock_rol.guardar.assert_called_once_with('Auditor', 'Rol para revisión de registros', '1', 12345678)
    mock_notificacion.crear.assert_called_once()


@patch('controllers.rolcontroller.NotificacionManager')
@patch('controllers.rolcontroller.Rol')
def test_editar_rol_post(mock_rol, mock_notificacion, client):
    """Prueba de humo para la actualización de un rol existente."""
    iniciar_sesion_test(client)

    response = client.post('/roles/editar/1', data={
        'nombre_rol': 'Administrador General',
        'descripcion_rol': 'Actualización de descripción',
        'estatus': 1
    })

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Rol actualizado correctamente"

    mock_rol.actualizar.assert_called_once_with(1, 'Administrador General', 'Actualización de descripción', '1', 12345678)
    mock_notificacion.crear.assert_called_once()


@patch('controllers.rolcontroller.NotificacionManager')
@patch('controllers.rolcontroller.Rol')
def test_eliminar_rol_post(mock_rol, mock_notificacion, client):
    """Prueba de humo para la desactivación o eliminación lógica de un rol."""
    iniciar_sesion_test(client)

    response = client.post('/roles/eliminar/2')

    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["status"] == "success"
    assert json_data["message"] == "Rol desactivado/eliminado correctamente"

    mock_rol.eliminar.assert_called_once_with(2, 12345678)
    mock_notificacion.crear.assert_called_once()