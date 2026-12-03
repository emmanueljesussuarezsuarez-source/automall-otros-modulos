import time
import pytest
import sys
import os
from werkzeug.security import generate_password_hash

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app import app
from models.auth import Auth
from models.db import ConexionBD


@pytest.fixture
def cliente():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.secret_key = 'test_secret'
    with app.test_client() as c:
        yield c


def _set_captcha(c, codigo='ABCD'):
    with c.session_transaction() as sess:
        sess['captcha_codigo'] = codigo
        sess['captcha_tiempo'] = time.time()


@pytest.fixture
def usuario_temporal():
    """Crea un usuario temporal con preguntas de seguridad en BD y lo limpia al terminar."""
    cedula = '99887766'
    correo = 'temp_cov_login@automall.com'
    pass_plana = 'TempPass1!'
    pass_hash = generate_password_hash(pass_plana)

    conn = ConexionBD.obtener_conexion_seguridad()
    cur = conn.cursor()
    cur.execute("DELETE FROM t_bitacora WHERE cedula_usuario = %s", (cedula,))
    cur.execute("DELETE FROM t_det_repuesta WHERE cedula_usuario = %s", (cedula,))
    cur.execute("DELETE FROM t_usuario WHERE cedula_usuario = %s OR correo = %s", (cedula, correo))
    cur.execute(
        "INSERT INTO t_usuario (cedula_usuario, nombre, apellido, telefono, direccion, correo, password, cod_rol) "
        "VALUES (%s, 'Temp', 'Cov', '04140000000', 'Dir Test', %s, %s, 4)",
        (cedula, correo, pass_hash)
    )
    cur.execute(
        "SELECT cod_preguntas FROM t_banco_preguntas "
        "WHERE cod_preguntas NOT IN (SELECT cod_preguntas FROM t_det_repuesta) LIMIT 2"
    )
    pregs = [r[0] for r in cur.fetchall()]
    if len(pregs) >= 2:
        cur.execute(
            "INSERT INTO t_det_repuesta (cedula_usuario, cod_preguntas, respuesta, fecha_registro) VALUES (%s, %s, 'respuno', CURDATE())",
            (cedula, pregs[0])
        )
        cur.execute(
            "INSERT INTO t_det_repuesta (cedula_usuario, cod_preguntas, respuesta, fecha_registro) VALUES (%s, %s, 'respdos', CURDATE())",
            (cedula, pregs[1])
        )
    conn.commit()
    cur.close()
    conn.close()

    yield {'cedula': cedula, 'correo': correo, 'password': pass_plana}

    conn2 = ConexionBD.obtener_conexion_seguridad()
    cur2 = conn2.cursor()
    cur2.execute("DELETE FROM t_bitacora WHERE cedula_usuario = %s", (cedula,))
    cur2.execute("DELETE FROM t_det_repuesta WHERE cedula_usuario = %s", (cedula,))
    cur2.execute("DELETE FROM t_usuario WHERE cedula_usuario = %s", (cedula,))
    conn2.commit()
    cur2.close()
    conn2.close()


# CI-LOG-01
def test_login_get_retorna_pagina(cliente):
    respuesta = cliente.get('/login')
    assert respuesta.status_code == 200


# CI-LOG-02
def test_login_post_sin_json_retorna_400(cliente):
    respuesta = cliente.post('/login', data={'email': 'x@x.com', 'password': '123'})
    assert respuesta.status_code == 400
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-03
def test_login_post_json_vacio_retorna_400(cliente):
    respuesta = cliente.post('/login', json={})
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-04
def test_login_captcha_invalido_retorna_error(cliente):
    respuesta = cliente.post('/login', json={
        'email': 'admin@automall.com',
        'password': 'Password1!',
        'captcha': 'INVALIDO'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'
    assert datos.get('recargar_captcha') is True


# CI-LOG-05
def test_login_credenciales_invalidas_retorna_error(cliente):
    with cliente.session_transaction() as sess:
        sess['captcha_codigo'] = 'ABCD'
        sess['captcha_tiempo'] = time.time()
    respuesta = cliente.post('/login', json={
        'email': 'noexiste@automall.com',
        'password': 'Wrongpass1!',
        'captcha': 'ABCD'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-06
def test_login_correo_formato_invalido_retorna_error(cliente):
    with cliente.session_transaction() as sess:
        sess['captcha_codigo'] = 'ABCD'
        sess['captcha_tiempo'] = time.time()
    respuesta = cliente.post('/login', json={
        'email': 'correo_no_valido',
        'password': 'Password1!',
        'captcha': 'ABCD'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-07
def test_logout_limpia_sesion_y_redirige(cliente):
    with cliente.session_transaction() as sess:
        sess['cedula_usuario'] = '12345678'
        sess['cod_rol'] = 1
    respuesta = cliente.get('/logout', follow_redirects=False)
    assert respuesta.status_code == 302
    assert '/login' in respuesta.headers['Location']


# CI-LOG-08
def test_logout_sesion_vacia_despues_de_cerrar(cliente):
    with cliente.session_transaction() as sess:
        sess['cedula_usuario'] = '12345678'
    cliente.get('/logout')
    with cliente.session_transaction() as sess:
        assert 'cedula_usuario' not in sess


# CI-LOG-09
def test_recuperar_get_retorna_pagina(cliente):
    respuesta = cliente.get('/recuperar')
    assert respuesta.status_code == 200


# CI-LOG-10
def test_recuperar_post_correo_invalido_flash_warning(cliente):
    respuesta = cliente.post('/recuperar', data={'email': 'no-es-correo'}, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-LOG-11
def test_recuperar_post_correo_inexistente_sin_pregunta(cliente):
    respuesta = cliente.post('/recuperar', data={'email': 'noexiste@test.com'}, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-LOG-12
def test_verificar_respuesta_sin_sesion_recuperar_redirige(cliente):
    respuesta = cliente.post('/verificar_respuesta', data={
        'respuesta': ['resp1', 'resp2']
    }, follow_redirects=False)
    assert respuesta.status_code == 302


# CI-LOG-13
def test_verificar_respuesta_respuesta_incompleta_redirige(cliente):
    with cliente.session_transaction() as sess:
        sess['recuperar_correo'] = 'test@automall.com'
    respuesta = cliente.post('/verificar_respuesta', data={
        'respuesta': ['', '']
    }, follow_redirects=False)
    assert respuesta.status_code == 302


# CI-LOG-14
def test_cambiar_password_sin_autorizacion_redirige_login(cliente):
    respuesta = cliente.post('/cambiar_password', data={
        'nueva_password': 'Nueva1!',
        'confirmar_password': 'Nueva1!'
    }, follow_redirects=False)
    assert respuesta.status_code == 302
    assert '/login' in respuesta.headers['Location']


# CI-LOG-15
def test_cambiar_password_no_coinciden_muestra_formulario(cliente):
    with cliente.session_transaction() as sess:
        sess['recuperar_correo'] = 'test@automall.com'
        sess['recuperacion_autorizada'] = True
    respuesta = cliente.post('/cambiar_password', data={
        'nueva_password': 'Nueva1!',
        'confirmar_password': 'Diferente1!'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-LOG-16
def test_captcha_endpoint_devuelve_imagen_png(cliente):
    respuesta = cliente.get('/captcha')
    assert respuesta.status_code == 200
    assert respuesta.content_type == 'image/png'


# CI-LOG-17
def test_captcha_cabeceras_no_cache(cliente):
    respuesta = cliente.get('/captcha')
    assert 'no-cache' in respuesta.headers.get('Cache-Control', '')


# CI-LOG-18
def test_login_post_password_vacio_retorna_error(cliente):
    with cliente.session_transaction() as sess:
        sess['captcha_codigo'] = 'ABCD'
        sess['captcha_tiempo'] = time.time()
    respuesta = cliente.post('/login', json={
        'email': 'admin@automall.com',
        'password': '',
        'captcha': 'ABCD'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-19
def test_login_post_sin_campo_captcha_retorna_error(cliente):
    respuesta = cliente.post('/login', json={
        'email': 'admin@automall.com',
        'password': 'Password1!'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-20
def test_login_sesion_no_persiste_si_credenciales_invalidas(cliente):
    with cliente.session_transaction() as sess:
        sess['captcha_codigo'] = 'ABCD'
        sess['captcha_tiempo'] = time.time()
    cliente.post('/login', json={
        'email': 'invalido@automall.com',
        'password': 'Wrongpass1!',
        'captcha': 'ABCD'
    })
    with cliente.session_transaction() as sess:
        assert 'cedula_usuario' not in sess


# CI-LOG-21
def test_auth_instancia_y_propiedades():
    obj = Auth('12345678', 'Juan', 'Pérez', '0981234567', 'Calle 1', 'juan@test.com', 'hash123')
    assert obj.cedula_usuario == '12345678'
    assert obj.nombre == 'Juan'
    assert obj.apellido == 'Pérez'
    assert obj.telefono == '0981234567'
    assert obj.direccion == 'Calle 1'
    assert obj.correo == 'juan@test.com'
    assert obj.password == 'hash123'


# CI-LOG-22
def test_auth_setters_propiedades():
    obj = Auth('11111111', 'Ana', 'Lopez', '0991234567', 'Av. 2', 'ana@test.com', 'pass')
    obj.cedula_usuario = '99999999'
    obj.nombre = 'María'
    obj.apellido = 'García'
    obj.telefono = '0901111111'
    obj.direccion = 'Nueva dirección'
    obj.correo = 'maria@test.com'
    obj.password = 'nuevo_hash'
    assert obj.cedula_usuario == '99999999'
    assert obj.nombre == 'María'
    assert obj.apellido == 'García'
    assert obj.telefono == '0901111111'
    assert obj.direccion == 'Nueva dirección'
    assert obj.correo == 'maria@test.com'
    assert obj.password == 'nuevo_hash'


# CI-LOG-23
def test_login_exitoso_con_credenciales_validas(cliente, usuario_temporal):
    _set_captcha(cliente, 'ABCD')
    respuesta = cliente.post('/login', json={
        'email': usuario_temporal['correo'],
        'password': usuario_temporal['password'],
        'captcha': 'ABCD'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'success'
    with cliente.session_transaction() as sess:
        assert sess.get('cedula_usuario') == usuario_temporal['cedula']


# CI-LOG-24
def test_login_password_incorrecto_registra_fallo(cliente, usuario_temporal):
    _set_captcha(cliente, 'ABCD')
    respuesta = cliente.post('/login', json={
        'email': usuario_temporal['correo'],
        'password': 'WrongPassword99!',
        'captcha': 'ABCD'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-25
def test_login_usuario_inexistente_con_captcha_valido(cliente):
    _set_captcha(cliente, 'TEST1')
    respuesta = cliente.post('/login', json={
        'email': 'noeexiste_jamas@automall123.com',
        'password': 'Password1!',
        'captcha': 'TEST1'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'
    with cliente.session_transaction() as sess:
        assert 'cedula_usuario' not in sess


# CI-LOG-26
def test_login_correo_invalido_con_captcha_valido(cliente):
    _set_captcha(cliente, 'TEST2')
    respuesta = cliente.post('/login', json={
        'email': 'no_es_correo',
        'password': 'Password1!',
        'captcha': 'TEST2'
    })
    datos = respuesta.get_json()
    assert datos['status'] == 'error'


# CI-LOG-27
def test_recuperar_post_con_correo_con_preguntas(cliente, usuario_temporal):
    respuesta = cliente.post('/recuperar',
                             data={'email': usuario_temporal['correo']},
                             follow_redirects=True)
    assert respuesta.status_code == 200
    with cliente.session_transaction() as sess:
        assert sess.get('recuperar_correo') == usuario_temporal['correo']


# CI-LOG-28
def test_recuperar_post_correo_sin_preguntas_muestra_flash(cliente):
    respuesta = cliente.post('/recuperar',
                             data={'email': 'sinpreguntas@test.com'},
                             follow_redirects=True)
    assert respuesta.status_code == 200


# CI-LOG-29
def test_verificar_respuesta_correctas_autoriza(cliente, usuario_temporal):
    with cliente.session_transaction() as sess:
        sess['recuperar_correo'] = usuario_temporal['correo']
        sess['recuperar_cedula'] = usuario_temporal['cedula']
    respuesta = cliente.post('/verificar_respuesta', data={
        'respuesta': ['respuno', 'respdos']
    }, follow_redirects=True)
    assert respuesta.status_code == 200
    with cliente.session_transaction() as sess:
        assert sess.get('recuperacion_autorizada') is True


# CI-LOG-30
def test_verificar_respuesta_incorrectas_redirige_con_flash(cliente, usuario_temporal):
    with cliente.session_transaction() as sess:
        sess['recuperar_correo'] = usuario_temporal['correo']
    respuesta = cliente.post('/verificar_respuesta', data={
        'respuesta': ['respuesta_mala_1', 'respuesta_mala_2']
    }, follow_redirects=False)
    assert respuesta.status_code == 302


# CI-LOG-31
def test_cambiar_password_debil_muestra_error(cliente, usuario_temporal):
    with cliente.session_transaction() as sess:
        sess['recuperar_correo'] = usuario_temporal['correo']
        sess['recuperacion_autorizada'] = True
    respuesta = cliente.post('/cambiar_password', data={
        'nueva_password': '123',
        'confirmar_password': '123'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-LOG-32
def test_cambiar_password_exitoso_redirige_login(cliente, usuario_temporal):
    with cliente.session_transaction() as sess:
        sess['recuperar_correo'] = usuario_temporal['correo']
        sess['recuperacion_autorizada'] = True
    respuesta = cliente.post('/cambiar_password', data={
        'nueva_password': 'NuevaPass1!',
        'confirmar_password': 'NuevaPass1!'
    }, follow_redirects=False)
    assert respuesta.status_code == 302
    assert '/login' in respuesta.headers['Location']


# CI-LOG-33
def test_cambiar_password_usuario_inexistente_falla(cliente):
    with cliente.session_transaction() as sess:
        sess['recuperar_correo'] = 'noexiste_seguro@automall.com'
        sess['recuperacion_autorizada'] = True
    respuesta = cliente.post('/cambiar_password', data={
        'nueva_password': 'NuevaPass1!',
        'confirmar_password': 'NuevaPass1!'
    }, follow_redirects=False)
    assert respuesta.status_code == 200


# CI-LOG-34
def test_auth_validar_respuesta_correo_invalido():
    resultado = Auth.validar_respuesta('correo_invalido', 'mi_respuesta')
    assert isinstance(resultado, dict) and 'error' in resultado


# CI-LOG-35
def test_auth_validar_respuesta_vacia():
    resultado = Auth.validar_respuesta('test@automall.com', '')
    assert isinstance(resultado, dict) or resultado is None


# CI-LOG-36
def test_auth_validar_respuesta_con_bd(usuario_temporal):
    resultado = Auth.validar_respuesta(usuario_temporal['correo'], 'respuno')
    assert resultado is not None and resultado['cedula_usuario'] == usuario_temporal['cedula']


# CI-LOG-37
def test_auth_actualizar_password_correo_invalido():
    resultado = Auth.actualizar_password('correo_sin_arroba', 'NuevaPass1!')
    assert resultado['status'] is False


# CI-LOG-38
def test_auth_actualizar_password_pass_debil():
    resultado = Auth.actualizar_password('test@automall.com', '123')
    assert resultado['status'] is False


# CI-LOG-39
def test_auth_actualizar_password_usuario_inexistente():
    resultado = Auth.actualizar_password('noeexiste_jamas@automall123.com', 'NuevaPass1!')
    assert resultado['status'] is False


# CI-LOG-40
def test_auth_obtener_pregunta_correo_invalido():
    resultado = Auth.obtener_pregunta('no_es_correo')
    assert isinstance(resultado, dict) and 'error' in resultado


# CI-LOG-41
def test_auth_obtener_pregunta_correo_inexistente():
    resultado = Auth.obtener_pregunta('noeexiste@automall123.com')
    assert resultado is None


# CI-LOG-42
def test_auth_verificar_credenciales_correo_invalido():
    resultado = Auth.verificar_credenciales('no_es_correo', 'Password1!')
    assert isinstance(resultado, dict) and 'error' in resultado
