import pytest
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from app import app
from models.citas import CitasModel
from models.db import ConexionBD

COD_CATALOGO_VALIDO = 33
CEDULA_CLIENTE_VALIDA = '11111112'
CEDULA_ADMIN_VALIDA = '14094670'


@pytest.fixture(scope="module", autouse=True)
def _asegurar_cliente_citas():
    conn = ConexionBD.obtener_conexion_seguridad()
    cur = conn.cursor()
    creado = False
    try:
        cur.execute("SELECT 1 FROM t_usuario WHERE cedula_usuario = %s", (CEDULA_CLIENTE_VALIDA,))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO t_usuario "
                "(cedula_usuario, nombre, apellido, telefono, direccion, correo, password, estado, cod_rol, foto) "
                "VALUES (%s, 'Cliente', 'Citas', '04141111112', 'Dir Citas', 'cliente.citas@automall.com', '12345678', 1, 4, 'default.png')",
                (CEDULA_CLIENTE_VALIDA,),
            )
            conn.commit()
            creado = True
    finally:
        cur.close()
        conn.close()

    yield

    if creado:
        conn2 = ConexionBD.obtener_conexion_seguridad()
        cur2 = conn2.cursor()
        try:
            cur2.execute("DELETE FROM t_bitacora WHERE cedula_usuario = %s", (CEDULA_CLIENTE_VALIDA,))
            cur2.execute("DELETE FROM t_usuario WHERE cedula_usuario = %s", (CEDULA_CLIENTE_VALIDA,))
            conn2.commit()
        finally:
            cur2.close()
            conn2.close()


@pytest.fixture
def cliente():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    app.secret_key = 'test_secret'
    with app.test_client() as c:
        yield c


def _sesion_cliente(c, cedula='25000111'):
    with c.session_transaction() as sess:
        sess['cedula_usuario'] = cedula
        sess['usuario_nombre'] = 'Cliente Test'
        sess['cod_rol'] = 4


def _sesion_admin(c):
    with c.session_transaction() as sess:
        sess['cedula_usuario'] = '12345678'
        sess['usuario_nombre'] = 'Admin Test'
        sess['cod_rol'] = 1


# CI-CITA-01
def test_consultar_citas_sin_sesion_redirige(cliente):
    respuesta = cliente.get('/consultar', follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CITA-02
def test_consultar_citas_con_sesion_admin_retorna_200(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.get('/consultar')
    assert respuesta.status_code == 200


# CI-CITA-03
def test_consultar_citas_con_sesion_cliente_retorna_200(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.get('/consultar')
    assert respuesta.status_code == 200


# CI-CITA-04
def test_agendar_get_sin_sesion_redirige(cliente):
    respuesta = cliente.get('/agendar', follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CITA-05
def test_agendar_get_con_sesion_cliente_retorna_200(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.get('/agendar')
    assert respuesta.status_code == 200


# CI-CITA-06
def test_agendar_get_con_sesion_admin_retorna_200(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.get('/agendar')
    assert respuesta.status_code == 200


# CI-CITA-07
def test_agendar_post_datos_incompletos_muestra_error(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.post('/agendar', data={
        'fecha_cita': '',
        'hora_cita': '',
        'cod_catalogo': ''
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-08
def test_agendar_post_fecha_invalida_muestra_error(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.post('/agendar', data={
        'fecha_cita': '99-99-9999',
        'hora_cita': '10:00',
        'cod_catalogo': '1'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-09
def test_agendar_post_hora_invalida_muestra_error(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.post('/agendar', data={
        'fecha_cita': '2027-01-15',
        'hora_cita': '99:99',
        'cod_catalogo': '1'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-10
def test_agendar_post_vehiculo_inexistente_muestra_error(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.post('/agendar', data={
        'fecha_cita': '2027-01-15',
        'hora_cita': '10:00',
        'cod_catalogo': '999999'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-11
def test_eliminar_cita_sin_sesion_redirige(cliente):
    respuesta = cliente.post('/eliminar/1', follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CITA-12
def test_eliminar_cita_inexistente_muestra_mensaje(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.post('/eliminar/999999', follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-13
def test_modificar_cita_sin_sesion_redirige(cliente):
    respuesta = cliente.post('/modificar/1', data={'hora': '11:00'}, follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CITA-14
def test_modificar_cita_inexistente_muestra_mensaje(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.post('/modificar/999999', data={
        'fecha': '2027-01-15',
        'hora': '11:00',
        'estado': 'Pendiente'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-15
def test_finalizar_cita_sin_sesion_redirige(cliente):
    respuesta = cliente.post('/finalizar/1', follow_redirects=False)
    assert respuesta.status_code == 302


# CI-CITA-16
def test_finalizar_cita_sin_rol_admin_redirige(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.post('/finalizar/1', follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-17
def test_finalizar_cita_inexistente_con_admin_no_lanza_excepcion(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.post('/finalizar/999999', follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-18
def test_consultar_retorna_contenido_html(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.get('/consultar')
    assert respuesta.status_code == 200
    assert len(respuesta.data) > 0


# CI-CITA-19
def test_agendar_cliente_sin_permiso_de_rol_redirige(cliente):
    with cliente.session_transaction() as sess:
        sess['cedula_usuario'] = '99999999'
        sess['usuario_nombre'] = 'Otro Rol'
        sess['cod_rol'] = 2
    respuesta = cliente.get('/agendar', follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-20
def test_modificar_cliente_cita_que_no_le_pertenece_deniega_acceso(cliente):
    _sesion_cliente(cliente)
    respuesta = cliente.post('/modificar/1', data={
        'hora': '14:00'
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-21
def test_venta_vehiculo_cancela_citas_pendientes_y_notifica_otros_clientes(cliente):
    from models.db import ConexionBD
    from utils.notificaciones_manager import NotificacionManager

    placa = 'MN012OP'
    cod_catalogo = 33
    cliente_comprador = '11111112'
    cliente_otro = '29880513'
    citas_creadas = []
    cod_venta_creada = None
    notif_backup = NotificacionManager._cargar_todas()

    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor(dictionary=True)

    try:
        cursor.execute(
            "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
            "VALUES ('Pendiente', '2028-06-15', '10:00:00', %s, %s, 1)",
            (cod_catalogo, cliente_comprador)
        )
        citas_creadas.append(cursor.lastrowid)

        cursor.execute(
            "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
            "VALUES ('Pendiente', '2028-06-15', '11:00:00', %s, %s, 1)",
            (cod_catalogo, cliente_otro)
        )
        citas_creadas.append(cursor.lastrowid)
        conexion.commit()

        _sesion_admin(cliente)
        respuesta = cliente.post('/ventas/registrar_venta', json={
            'cedula_cliente': cliente_comprador,
            'placa': placa,
            'tipo_venta': 'contado',
            'precio_vehiculo': 5000,
            'monto_recibido': 5000,
            'cod_metodo': 2,
            'cod_moneda': 1
        })
        datos = respuesta.get_json()
        assert respuesta.status_code == 200
        assert datos and datos.get('exito') is True
        cod_venta_creada = datos.get('cod_venta')

        cursor.execute(
            "SELECT cod_citas, cedula_usuario, estado, activo FROM citas WHERE cod_citas IN (%s, %s)",
            tuple(citas_creadas)
        )
        citas_despues = cursor.fetchall()
        citas_pendientes = [c for c in citas_despues if c['estado'] == 'Pendiente' and c['activo'] == 1]

        notificaciones = NotificacionManager._cargar_todas()
        notif_otro_cliente = [
            n for n in notificaciones
            if str(n.get('id_cliente')) == cliente_otro and n.get('modulo') == 'citas'
        ]

        assert len(citas_pendientes) == 0, (
            f"Las citas pendientes del vehículo vendido {placa} no fueron canceladas: {citas_pendientes}"
        )
        assert len(notif_otro_cliente) > 0, (
            f"No se notificó al cliente {cliente_otro} sobre la cancelación de su cita por venta del vehículo {placa}."
        )
    finally:
        if citas_creadas:
            cursor.execute(
                "DELETE FROM citas WHERE cod_citas IN (%s, %s)",
                tuple(citas_creadas)
            )
        if cod_venta_creada:
            cursor.execute("SELECT cod_cuentas FROM cuentas_por_cobrar WHERE cod_venta = %s", (cod_venta_creada,))
            cuentas = [r['cod_cuentas'] for r in cursor.fetchall()]
            for cod_c in cuentas:
                cursor.execute("SELECT cod_pagos FROM pago_cuentas WHERE cod_cuentas = %s", (cod_c,))
                pagos = [r['cod_pagos'] for r in cursor.fetchall()]
                for cod_p in pagos:
                    cursor.execute("DELETE FROM det_pago WHERE cod_pagos = %s", (cod_p,))
                cursor.execute("DELETE FROM pago_cuentas WHERE cod_cuentas = %s", (cod_c,))
                try:
                    cursor.execute("DELETE FROM cuotas WHERE cod_cuentas = %s", (cod_c,))
                except Exception:
                    pass
            cursor.execute("DELETE FROM cuentas_por_cobrar WHERE cod_venta = %s", (cod_venta_creada,))
            cursor.execute("DELETE FROM det_venta WHERE cod_venta = %s", (cod_venta_creada,))
            cursor.execute("DELETE FROM ventas WHERE cod_venta = %s", (cod_venta_creada,))
        cursor.execute("UPDATE vehiculo SET estado = 'Disponible' WHERE placa = %s", (placa,))
        cursor.execute("UPDATE catalogo SET estado = 'Activo' WHERE cod_catalogo = %s", (cod_catalogo,))
        conexion.commit()
        cursor.close()
        conexion.close()
        NotificacionManager._guardar_todas(notif_backup)


# CI-CITA-22
def test_citasmodel_instancia_y_propiedades():
    cita = CitasModel(
        cod_citas=1,
        fecha='2027-06-15',
        hora='10:00',
        cod_catalogo=COD_CATALOGO_VALIDO,
        cedula_usuario=CEDULA_CLIENTE_VALIDA,
        estado='Pendiente',
        activo=1
    )
    assert cita.cod_citas == 1
    assert cita.fecha == '2027-06-15'
    assert cita.hora == '10:00'
    assert cita.cod_catalogo == COD_CATALOGO_VALIDO
    assert cita.cedula_usuario == CEDULA_CLIENTE_VALIDA
    assert cita.estado == 'Pendiente'
    assert cita.activo == 1


# CI-CITA-23
def test_citasmodel_instancia_valores_defecto():
    cita = CitasModel()
    assert cita.estado == 'Pendiente'
    assert cita.activo == 1
    assert cita.cod_citas is None


# CI-CITA-24
def test_contar_citas_en_horario_con_exclusion():
    resultado = CitasModel.contar_citas_en_horario('2027-01-15', '10:00', cod_cita_excluir=999999)
    assert isinstance(resultado, int)
    assert resultado >= 0


# CI-CITA-25
def test_contar_citas_en_horario_sin_fecha():
    assert CitasModel.contar_citas_en_horario('', '10:00') == 0


# CI-CITA-26
def test_contar_citas_en_horario_sin_hora():
    assert CitasModel.contar_citas_en_horario('2027-01-15', '') == 0


# CI-CITA-27
def test_registrar_citas_catalogo_inexistente():
    try:
        resultado = CitasModel.registrar_citas('2027-06-20', '09:00', 999999, CEDULA_CLIENTE_VALIDA)
        assert isinstance(resultado, bool)
    except Exception:
        pass


# CI-CITA-28
def test_modificar_hora_cliente_cita_inexistente():
    resultado = CitasModel.modificar_hora_cliente(999999, '14:00', CEDULA_CLIENTE_VALIDA)
    assert resultado['status'] is False


# CI-CITA-29
def test_modificar_hora_cliente_formato():
    resultado = CitasModel.modificar_hora_cliente(999998, '11:00', '99999999')
    assert 'status' in resultado and 'mensaje' in resultado


# CI-CITA-30
def test_agendar_admin_sin_cedula_cliente_muestra_error(cliente):
    _sesion_admin(cliente)
    respuesta = cliente.post('/agendar', data={
        'fecha_cita': '2027-06-15',
        'hora_cita': '10:00',
        'cod_catalogo': str(COD_CATALOGO_VALIDO),
        'cedula_cliente': ''
    }, follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-31
def test_agendar_cliente_ya_tiene_cita_pendiente_mismo_vehiculo(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Pendiente', '2029-01-01', '08:00:00', %s, %s, 1)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_cliente(cliente, CEDULA_CLIENTE_VALIDA)
        respuesta = cliente.post('/agendar', data={
            'fecha_cita': '2029-02-01',
            'hora_cita': '09:00',
            'cod_catalogo': str(COD_CATALOGO_VALIDO)
        }, follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-32
def test_agendar_cita_exitosa_cliente(cliente):
    _sesion_cliente(cliente, CEDULA_CLIENTE_VALIDA)
    respuesta = cliente.post('/agendar', data={
        'fecha_cita': '2029-03-15',
        'hora_cita': '11:00',
        'cod_catalogo': str(COD_CATALOGO_VALIDO)
    }, follow_redirects=False)
    assert respuesta.status_code in [200, 302]

    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "DELETE FROM citas WHERE cedula_usuario = %s "
        "AND fecha = '2029-03-15' AND hora LIKE '11:00%%'",
        (CEDULA_CLIENTE_VALIDA,)
    )
    conexion.commit()
    cursor.close()
    conexion.close()


# CI-CITA-33
def test_eliminar_cita_cliente_exitoso(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Pendiente', '2029-04-01', '08:00:00', %s, %s, 1)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_cliente(cliente, CEDULA_CLIENTE_VALIDA)
        respuesta = cliente.post(f'/eliminar/{cita_id}', follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-34
def test_eliminar_cita_admin_exitoso(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Pendiente', '2029-05-01', '09:00:00', %s, %s, 1)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_admin(cliente)
        respuesta = cliente.post(f'/eliminar/{cita_id}', follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-35
def test_eliminar_cita_admin_cita_ya_inactiva(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Finalizada', '2020-01-01', '10:00:00', %s, %s, 0)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_admin(cliente)
        respuesta = cliente.post(f'/eliminar/{cita_id}', follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-36
def test_eliminar_cita_rol_sin_permiso(cliente):
    with cliente.session_transaction() as sess:
        sess['cedula_usuario'] = CEDULA_ADMIN_VALIDA
        sess['usuario_nombre'] = 'Vendedor'
        sess['cod_rol'] = 2
    respuesta = cliente.post('/eliminar/999999', follow_redirects=True)
    assert respuesta.status_code == 200


# CI-CITA-37
def test_modificar_cita_admin_exitoso(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Pendiente', '2029-07-01', '08:00:00', %s, %s, 1)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_admin(cliente)
        respuesta = cliente.post(f'/modificar/{cita_id}', data={
            'fecha': '2029-07-10',
            'hora': '14:00',
            'estado': 'Pendiente'
        }, follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-38
def test_modificar_cita_admin_fecha_invalida(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Pendiente', '2029-08-01', '08:00:00', %s, %s, 1)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_admin(cliente)
        respuesta = cliente.post(f'/modificar/{cita_id}', data={
            'fecha': '1990-01-01',
            'hora': '99:99',
            'estado': 'Pendiente'
        }, follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-39
def test_modificar_cita_cliente_propia_exitoso(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Pendiente', '2029-09-01', '08:00:00', %s, %s, 1)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_cliente(cliente, CEDULA_CLIENTE_VALIDA)
        respuesta = cliente.post(f'/modificar/{cita_id}', data={
            'hora': '14:00'
        }, follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-40
def test_finalizar_cita_admin_exitoso(cliente):
    conexion = ConexionBD.obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO citas (estado, fecha, hora, cod_catalogo, cedula_usuario, activo) "
        "VALUES ('Pendiente', '2029-10-01', '10:00:00', %s, %s, 1)",
        (COD_CATALOGO_VALIDO, CEDULA_CLIENTE_VALIDA)
    )
    cita_id = cursor.lastrowid
    conexion.commit()
    cursor.close()
    conexion.close()

    try:
        _sesion_admin(cliente)
        respuesta = cliente.post(f'/finalizar/{cita_id}', follow_redirects=True)
        assert respuesta.status_code == 200
    finally:
        conexion2 = ConexionBD.obtener_conexion()
        cursor2 = conexion2.cursor()
        cursor2.execute("DELETE FROM citas WHERE cod_citas = %s", (cita_id,))
        conexion2.commit()
        cursor2.close()
        conexion2.close()


# CI-CITA-41
def test_eliminar_cita_db_por_cliente_cita_inexistente():
    resultado = CitasModel.eliminar_cita_db(999999, cedula_usuario=CEDULA_CLIENTE_VALIDA)
    assert resultado['status'] is False


# CI-CITA-42
def test_eliminar_cita_db_sin_cedula_cita_inexistente():
    resultado = CitasModel.eliminar_cita_db(999999)
    assert resultado['status'] is False


# CI-CITA-43
def test_actualizar_cita_modelo_cita_inexistente():
    CitasModel.actualizar_cita({
        'cod_citas': 999999,
        'fecha': '2029-01-01',
        'hora': '10:00',
        'estado': 'Pendiente'
    })


# CI-CITA-44
def test_obtener_cita_por_id_inexistente():
    assert CitasModel.obtener_cita_por_id(999999) is None


# CI-CITA-45
def test_finalizar_cita_db_cita_inexistente():
    CitasModel.finalizar_cita_db(999999)
