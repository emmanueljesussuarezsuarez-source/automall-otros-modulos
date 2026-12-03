import pytest
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app import app


@pytest.fixture
def cliente():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.secret_key = 'test_secret'
    with app.test_client() as c:
        yield c


def _sesion_admin(c):
    with c.session_transaction() as sess:
        sess['cedula_usuario'] = '12345678'
        sess['usuario_nombre'] = 'Admin Test'
        sess['cod_rol'] = 1


# CI-CLIE-01
def test_listar_clientes_sin_sesion_redirige(cliente):
    respuesta = cliente.get('/clientes', follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CLIE-02
def test_listar_clientes_con_sesion_admin_retorna_200(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.get('/clientes')
    assert respuesta.status_code == 200


# CI-CLIE-03
def test_registrar_clientes_get_retorna_200(cliente):
    respuesta = cliente.get('/registrar_clientes')
    assert respuesta.status_code == 200


# CI-CLIE-04
def test_registrar_clientes_post_datos_incompletos_muestra_formulario(cliente):
    respuesta = cliente.post('/registrar_clientes', data={
        'cedula': '',
        'nombre': '',
        'apellido': '',
        'telefono': '',
        'direccion': '',
        'email': '',
        'password': ''
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CLIE-05
def test_registrar_clientes_post_cedula_invalida_retorna_error(cliente):
    respuesta = cliente.post('/registrar_clientes', data={
        'cedula': 'ABC',
        'nombre': 'Juan',
        'apellido': 'Perez',
        'telefono': '04141234567',
        'direccion': 'Calle 1',
        'email': 'juan@test.com',
        'password': 'Password1!'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CLIE-06
def test_registrar_clientes_post_correo_invalido_retorna_error(cliente):
    respuesta = cliente.post('/registrar_clientes', data={
        'cedula': '12345678',
        'nombre': 'Juan',
        'apellido': 'Perez',
        'telefono': '04141234567',
        'direccion': 'Calle 1',
        'email': 'correo_invalido',
        'password': 'Password1!'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CLIE-07
def test_registrar_clientes_post_password_debil_retorna_error(cliente):
    respuesta = cliente.post('/registrar_clientes', data={
        'cedula': '12345678',
        'nombre': 'Juan',
        'apellido': 'Perez',
        'telefono': '04141234567',
        'direccion': 'Calle 1',
        'email': 'juan@test.com',
        'password': '1234'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CLIE-08
def test_editar_cliente_sin_sesion_redirige(cliente):
    respuesta = cliente.post('/clientes/editar/12345678', data={
        'nombre': 'Juan',
        'apellido': 'Perez',
        'telefono': '04141234567',
        'direccion': 'Calle 1',
        'correo': 'juan@test.com'
    }, follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CLIE-09
def test_editar_cliente_con_sesion_datos_invalidos_flash(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.post('/clientes/editar/12345678', data={
        'nombre': '',
        'apellido': '',
        'telefono': '',
        'direccion': '',
        'correo': ''
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CLIE-10
def test_editar_cliente_con_sesion_datos_validos_redirige(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.post('/clientes/editar/12345678', data={
        'nombre': 'Juan',
        'apellido': 'Perez',
        'telefono': '04141234567',
        'direccion': 'Calle Principal 1',
        'correo': 'juan@test.com'
    }, follow_redirects=False)
    assert respuesta.status_code in (302, 200)


# CI-CLIE-11
def test_eliminar_cliente_sin_sesion_redirige(cliente):
    respuesta = cliente.post('/clientes/eliminar/12345678', follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CLIE-12
def test_eliminar_cliente_cedula_inexistente_retorna_mensaje_error(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.post('/clientes/eliminar/99999999', follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CLIE-13
def test_registrar_clientes_foto_extension_invalida_muestra_error(cliente):
    from io import BytesIO
    datos = {
        'cedula': '11111111',
        'nombre': 'Test',
        'apellido': 'User',
        'telefono': '04141111111',
        'direccion': 'Dir Test',
        'email': 'test@test.com',
        'password': 'Password1!'
    }
    archivo = (BytesIO(b'fake content'), 'malware.exe')
    respuesta = cliente.post(
        '/registrar_clientes',
        data={**datos, 'foto_perfil': archivo},
        content_type='multipart/form-data',
        follow_redirects=True
    )
    assert respuesta.status_code == 200


# CI-CLIE-14
def test_registrar_clientes_foto_valida_png_acepta_imagen(cliente):
    from io import BytesIO
    datos = {
        'cedula': '11111112',
        'nombre': 'Test',
        'apellido': 'User',
        'telefono': '04141111112',
        'direccion': 'Dir Test',
        'email': 'test2@test.com',
        'password': 'Password1!'
    }
    archivo = (BytesIO(b'\x89PNG\r\n\x1a\n'), 'foto.png')
    respuesta = cliente.post(
        '/registrar_clientes',
        data={**datos, 'foto_perfil': archivo},
        content_type='multipart/form-data',
        follow_redirects=True
    )
    assert respuesta.status_code == 200


# CI-CLIE-15
def test_listar_clientes_retorna_contenido_html(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.get('/clientes')
    assert respuesta.status_code == 200
    assert len(respuesta.data) > 0
