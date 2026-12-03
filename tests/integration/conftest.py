import os
import shutil
from unittest.mock import patch

import mysql.connector
import pytest

from app import app as flask_app
from config import Config
from models.db import ConexionBD
from utils.notificaciones_manager import FILE_PATH as NOTIF_FILE_PATH


def _credenciales_test(database: str) -> dict:
    return {
        "host": os.getenv("DB_TEST_HOST", Config.DB_NEGOCIO.get("host", "localhost")),
        "user": os.getenv("DB_TEST_USER", Config.DB_NEGOCIO.get("user", "root")),
        "password": os.getenv("DB_TEST_PASSWORD", Config.DB_NEGOCIO.get("password", "")),
        "database": database,
    }


def obtener_conexion_negocio_test():
    """Abre conexión real contra MySQL garantizando que sea automall_test con autocommit."""
    conn = mysql.connector.connect(**_credenciales_test("automall_test"), autocommit=True)
    assert conn.database == "automall_test", (
        f"ALERTA DE SEGURIDAD: Se detectó conexión a '{conn.database}'. "
        "Las pruebas de integración SOLO pueden ejecutarse en 'automall_test'."
    )
    return conn


def obtener_conexion_seguridad_test():
    """Abre conexión real contra MySQL garantizando que sea seguridad_test con autocommit."""
    conn = mysql.connector.connect(**_credenciales_test("seguridad_test"), autocommit=True)
    assert conn.database == "seguridad_test", (
        f"ALERTA DE SEGURIDAD: Se detectó conexión a '{conn.database}'. "
        "Las pruebas de integración SOLO pueden ejecutarse en 'seguridad_test'."
    )
    return conn


@pytest.fixture(scope="session")
def app_real():
    """Retorna la instancia real de Flask (app.py) configurada en modo TESTING."""
    flask_app.config["TESTING"] = True
    return flask_app


@pytest.fixture
def client_real(app_real):
    """Cliente HTTP sobre la aplicación Flask real con todos sus Blueprints y plantillas."""
    with app_real.test_client() as client:
        yield client


@pytest.fixture
def usuario_autorizado_vehiculos():
    """
    Consulta en la BD 'seguridad' un usuario real cuyo rol posea permisos
    CREAR, LEER, ACTUALIZAR y ELIMINAR sobre el módulo 'Vehiculos'.
    """
    conexion = ConexionBD.obtener_conexion_seguridad()
    cursor = conexion.cursor(dictionary=True)
    try:
        sql = """
            SELECT u.cedula_usuario, u.cod_rol
            FROM t_usuario u
            INNER JOIN t_rol_permiso rp ON rp.cod_rol = u.cod_rol
            INNER JOIN t_permiso p ON rp.cod_permiso = p.cod_permiso
            INNER JOIN t_modulo m ON p.cod_modulo = m.cod_modulo
            INNER JOIN t_acciones a ON p.cod_accion = a.cod_accion
            WHERE m.nombre_modulo = 'Vehiculos'
              AND a.nom_accion IN ('CREAR', 'LEER', 'ACTUALIZAR', 'ELIMINAR')
            GROUP BY u.cedula_usuario, u.cod_rol
            HAVING COUNT(DISTINCT a.nom_accion) = 4
            LIMIT 1
        """
        cursor.execute(sql)
        usuario = cursor.fetchone()
        if not usuario:
            pytest.skip(
                "No se encontró en BD 'seguridad' un usuario con los 4 permisos sobre el módulo 'Vehiculos'."
            )
        return usuario
    finally:
        cursor.close()
        conexion.close()


@pytest.fixture(autouse=True)
def respaldar_notificaciones_json():
    """
    Respalda data/notificaciones.json antes de cada prueba de integración
    y lo restaura al finalizar para no dejar notificaciones ficticias.
    """
    backup_path = f"{NOTIF_FILE_PATH}.bak_test"
    existia = os.path.exists(NOTIF_FILE_PATH)
    if existia:
        shutil.copy2(NOTIF_FILE_PATH, backup_path)

    yield

    if existia and os.path.exists(backup_path):
        shutil.move(backup_path, NOTIF_FILE_PATH)
    elif not existia and os.path.exists(NOTIF_FILE_PATH):
        os.remove(NOTIF_FILE_PATH)


def _es_suite_tsm(request) -> bool:
    nombre = getattr(request.module, "__name__", "")
    return any(
        clave in nombre
        for clave in (
            "test_taller_integration",
            "test_servicios_integration",
            "test_mantenimiento_operacional_integration",
        )
    )


@pytest.fixture(autouse=True)
def aislar_y_limpiar_tsm(request):
    """
    Para las suites de Taller, Servicios y Mantenimiento Operacional,
    redirige ConexionBD a automall_test / seguridad_test y garantiza tablas limpias.
    """
    if not _es_suite_tsm(request):
        yield
        return

    conn_sec = obtener_conexion_seguridad_test()
    cur_sec = conn_sec.cursor()
    try:
        cur_sec.execute("DELETE FROM t_bitacora;")
        cur_sec.execute(
            """
            INSERT INTO t_usuario
                (cedula_usuario, nombre, apellido, telefono, direccion, correo, password, estado, cod_rol, foto)
            SELECT '7423045', 'Ana', 'Valencia', '04141234567', 'Oficina AutoMall', 'ana.taller@automall.com', '12345678', 1, 1, 'default.png'
            WHERE NOT EXISTS (SELECT 1 FROM t_usuario WHERE cedula_usuario = '7423045');
            """
        )
    finally:
        cur_sec.close()
        conn_sec.close()

    conn = obtener_conexion_negocio_test()
    cursor = conn.cursor()
    try:
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
        cursor.execute("DELETE FROM mantenimiento_cant;")
        cursor.execute("DELETE FROM det_mantenimiento;")
        cursor.execute("DELETE FROM mantenimiento;")
        cursor.execute("DELETE FROM det_servicios;")
        cursor.execute("DELETE FROM servicios;")
        cursor.execute("DELETE FROM taller;")
        cursor.execute("UPDATE vehiculo SET estado = 'Disponible' WHERE placa IN ('GH567IJ', 'IJ678KL');")
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
    finally:
        cursor.close()
        conn.close()

    with patch("models.db.ConexionBD.obtener_conexion", side_effect=obtener_conexion_negocio_test), \
         patch("models.db.ConexionBD.obtener_conexion_seguridad", side_effect=obtener_conexion_seguridad_test):
        yield


@pytest.fixture
def app_client(app_real):
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False
    with flask_app.test_client() as client:
        with client.session_transaction() as sess:
            sess.clear()
        yield client


@pytest.fixture
def cliente_autenticado(app_client):
    """Sesión con cédula 7423045 y rol autorizado para Taller/Servicios/Mantenimiento."""
    with app_client.session_transaction() as sess:
        sess["cedula_usuario"] = "7423045"
        sess["usuario_nombre"] = "Ana Valencia"
        sess["cod_rol"] = 1
    return app_client


@pytest.fixture
def cliente_super_usuario(app_client):
    """Sesión Superusuario (14094670)."""
    with app_client.session_transaction() as sess:
        sess["cedula_usuario"] = "14094670"
        sess["usuario_nombre"] = "yesenia"
        sess["cod_rol"] = 1
    return app_client


@pytest.fixture
def cliente_sin_permiso(app_client):
    """Sesión Rol 3 (Vendedor) sin permisos en Taller/Servicios/Mantenimiento."""
    with app_client.session_transaction() as sess:
        sess["cedula_usuario"] = "5639599"
        sess["usuario_nombre"] = "jeymar"
        sess["cod_rol"] = 3
    return app_client


@pytest.fixture
def taller_de_prueba():
    """Inserta un taller temporal en automall_test para pruebas de mantenimiento operacional."""
    conn = obtener_conexion_negocio_test()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO taller (nombre_taller, direccion, estado) VALUES ('Taller Mecánico Central', 'Av Test 100', '1');"
        )
        cod_taller = cur.lastrowid
        return cod_taller
    finally:
        cur.close()
        conn.close()
