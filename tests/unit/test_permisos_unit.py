import pytest
from models.permiso import Permiso
from models.db import ConexionBD
from models.bitacora import Bitacora


# ==============================================================================
# PRUEBAS UNITARIAS: CONSULTAS DE CATÁLOGOS ACTIVOS (MODELO PERMISO)
# ==============================================================================

def test_unit_permiso_obtener_roles_exitoso(mocker):
    """Unitaria: Verifica roles activos ordenados por código y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    roles_ficticios = [{"cod_rol": 1, "nombre_rol": "Admin", "estatus": 1}]

    mock_cursor.fetchall.return_value = roles_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.obtener_roles()

    assert resultado == roles_ficticios
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM t_rol WHERE estatus = 1 ORDER BY cod_rol ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_obtener_modulos_activos_exitoso(mocker):
    """Unitaria: Verifica módulos activos ordenados por nombre y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    modulos_ficticios = [{"cod_modulo": 1, "nombre_modulo": "Bancos", "estatus": 1}]

    mock_cursor.fetchall.return_value = modulos_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.obtener_modulos_activos()

    assert resultado == modulos_ficticios
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM t_modulo WHERE estatus = 1 ORDER BY nombre_modulo ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_obtener_acciones_activas_exitoso(mocker):
    """Unitaria: Verifica acciones activas ordenadas por nombre y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    acciones_ficticias = [{"cod_accion": 1, "nom_accion": "LEER", "estatus": 1}]

    mock_cursor.fetchall.return_value = acciones_ficticias
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.obtener_acciones_activas()

    assert resultado == acciones_ficticias
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM t_acciones WHERE estatus = 1 ORDER BY nom_accion ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: PERMISOS ASIGNADOS A UN ROL
# ==============================================================================

def test_unit_permiso_obtener_permisos_asignados_rol(mocker):
    """Unitaria: Verifica formato 'modulo-accion', parámetro cod_rol y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()

    registros_ficticios = [
        {"cod_modulo": 5, "cod_accion": 2},
        {"cod_modulo": 10, "cod_accion": 1}
    ]
    mock_cursor.fetchall.return_value = registros_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.obtener_permisos_asignados_rol(2)

    assert resultado == ["5-2", "10-1"]
    _, params = mock_cursor.execute.call_args[0]
    assert params == (2,)
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_obtener_permisos_asignados_rol_sin_permisos(mocker):
    """Unitaria: Verifica retorno [] cuando el rol no posee permisos asignados."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = []
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.obtener_permisos_asignados_rol(99)

    assert resultado == []
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_obtener_permisos_asignados_rol_falla_retorna_vacio(mocker):
    """Unitaria: Retorna [] si ocurre excepción SQL y garantiza cierre de recursos en finally."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Error de conexión")
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.obtener_permisos_asignados_rol(2)

    assert resultado == []
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: SINCRONIZACIÓN DE PERMISOS (TRANSACCIONAL)
# ==============================================================================

def test_unit_permiso_sincronizar_permisos_existentes_exitoso(mocker):
    """Unitaria: Borra permisos previos, reutiliza cod_permiso existente y hace commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {"cod_permiso": 15}
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Permiso.sincronizar_permisos(cod_rol=2, lista_mod_acc=["1-2"], cedula="12345678")

    assert resultado == {"status": True}
    mock_cursor.execute.assert_any_call("DELETE FROM t_rol_permiso WHERE cod_rol = %s", (2,))
    mock_cursor.execute.assert_any_call("SELECT cod_permiso FROM t_permiso WHERE cod_modulo = %s AND cod_accion = %s", ("1", "2"))
    mock_cursor.execute.assert_any_call("INSERT INTO t_rol_permiso (cod_rol, cod_permiso) VALUES (%s, %s)", (2, 15))
    sqls = [c.args[0] for c in mock_cursor.execute.call_args_list]
    assert not any("INSERT INTO t_permiso" in s for s in sqls)
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=23)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_sincronizar_permisos_crea_permiso_nuevo_y_mixto(mocker):
    """Unitaria: Verifica creación en t_permiso (else) cuando no existe, usando lastrowid."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    # Primer permiso ya existe (15); segundo no existe (None -> se crea con lastrowid=99)
    mock_cursor.fetchone.side_effect = [{"cod_permiso": 15}, None]
    mock_cursor.lastrowid = 99
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Permiso.sincronizar_permisos(cod_rol=3, lista_mod_acc=["1-2", "4-3"], cedula="12345678")

    assert resultado == {"status": True}
    mock_cursor.execute.assert_any_call("INSERT INTO t_permiso (cod_modulo, cod_accion) VALUES (%s, %s)", ("4", "3"))
    mock_cursor.execute.assert_any_call("INSERT INTO t_rol_permiso (cod_rol, cod_permiso) VALUES (%s, %s)", (3, 15))
    mock_cursor.execute.assert_any_call("INSERT INTO t_rol_permiso (cod_rol, cod_permiso) VALUES (%s, %s)", (3, 99))
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=23)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


@pytest.mark.parametrize("lista_vacia", [[], None])
def test_unit_permiso_sincronizar_lista_vacia_solo_elimina(mocker, lista_vacia):
    """Unitaria (Partición vacía): Al revocar todos los permisos solo ejecuta DELETE y commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Permiso.sincronizar_permisos(cod_rol=2, lista_mod_acc=lista_vacia, cedula="12345678")

    assert resultado == {"status": True}
    mock_cursor.execute.assert_called_once_with("DELETE FROM t_rol_permiso WHERE cod_rol = %s", (2,))
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=23)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_sincronizar_formato_invalido_hace_rollback(mocker):
    """Unitaria: Si un ítem no tiene formato 'mod-acc', captura ValueError y hace rollback."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Permiso.sincronizar_permisos(cod_rol=2, lista_mod_acc=["formato_sin_guion"], cedula="12345678")

    assert resultado["status"] is False
    assert "error" in resultado
    mock_conexion.rollback.assert_called_once()
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_sincronizar_permisos_con_rollback_en_error_sql(mocker):
    """Unitaria: Ejecuta rollback, no registra bitácora y cierra recursos si falla SQL."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Fallo de integridad")
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Permiso.sincronizar_permisos(cod_rol=2, lista_mod_acc=["1-2"], cedula="12345678")

    assert resultado["status"] is False
    assert "Fallo de integridad" in resultado["error"]
    mock_conexion.rollback.assert_called_once()
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: VERIFICACIÓN DE ACCESO
# ==============================================================================

@pytest.mark.parametrize("tipo_invalido", ["p_invalido", "", None])
def test_unit_permiso_verificar_acceso_tipo_invalido_sin_abrir_bd(mocker, tipo_invalido):
    """Unitaria: Retorna False de inmediato sin abrir conexión si tipo_permiso no existe en mapeo."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad")

    resultado = Permiso.verificar_acceso(cod_rol=1, modulo="Bancos", tipo_permiso=tipo_invalido)

    assert resultado is False
    espia_bd.assert_not_called()


@pytest.mark.parametrize(
    "tipo_permiso, accion_esperada",
    [
        ("p_crear", "CREAR"),
        ("p_leer", "LEER"),
        ("p_actualizar", "ACTUALIZAR"),
        ("p_eliminar", "ELIMINAR"),
    ]
)
def test_unit_permiso_verificar_acceso_autorizado_todos_los_tipos(mocker, tipo_permiso, accion_esperada):
    """Unitaria: Valida el mapeo correcto de los 4 permisos y retorno True cuando autorizado > 0."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {"autorizado": 1}
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.verificar_acceso(cod_rol=2, modulo="Bancos", tipo_permiso=tipo_permiso)

    assert resultado is True
    _, params = mock_cursor.execute.call_args[0]
    assert params == (2, "Bancos", accion_esperada)
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_verificar_acceso_no_autorizado(mocker):
    """Unitaria: Retorna False si el conteo autorizado es 0 y cierra recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {"autorizado": 0}
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.verificar_acceso(cod_rol=2, modulo="Bancos", tipo_permiso="p_eliminar")

    assert resultado is False
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_verificar_acceso_fetchone_none(mocker):
    """Unitaria: Retorna False de forma segura si fetchone() devuelve None."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.verificar_acceso(cod_rol=2, modulo="Bancos", tipo_permiso="p_leer")

    assert resultado is False
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_permiso_verificar_acceso_error_bd_retorna_false(mocker):
    """Unitaria: Captura excepción SQL retornando False y cierra cursor y conexión."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Error de consulta")
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Permiso.verificar_acceso(cod_rol=2, modulo="Bancos", tipo_permiso="p_leer")

    assert resultado is False
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()