import pytest
from mysql.connector import Error
from models.rol import Rol
from models.db import ConexionBD
from models.bitacora import Bitacora


# ==============================================================================
# PRUEBAS UNITARIAS: VALIDACIONES DE NEGOCIO Y VALORES LÍMITE (MODELO ROL)
# ==============================================================================

@pytest.mark.parametrize("nombre_invalido", ["", None, "   ", "A", " A "])
def test_unit_rol_guardar_nombre_invalido_o_corto_falla_sin_abrir_bd(mocker, nombre_invalido):
    """Unitaria: Rechaza nombre vacío, None, solo espacios o < 2 caracteres sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad")

    with pytest.raises(Exception, match="Validación: El nombre del rol debe tener al menos 2 caracteres."):
        Rol.guardar(nombre_invalido, "Descripción válida", 1, "12345678")

    espia_bd.assert_not_called()


def test_unit_rol_guardar_nombre_largo_falla_sin_abrir_bd(mocker):
    """Unitaria (Valor límite > 50): Falla si el nombre supera 50 caracteres sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad")
    nombre_largo = "R" * 51

    with pytest.raises(Exception, match="Validación: El nombre del rol es demasiado largo"):
        Rol.guardar(nombre_largo, "Descripción válida", 1, "12345678")

    espia_bd.assert_not_called()


def test_unit_rol_guardar_descripcion_larga_falla_sin_abrir_bd(mocker):
    """Unitaria (Valor límite > 100): Falla si la descripción supera 100 caracteres sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad")
    descripcion_larga = "D" * 101

    with pytest.raises(Exception, match="Validación: La descripción excede el límite de 100 caracteres."):
        Rol.guardar("Administrador", descripcion_larga, 1, "12345678")

    espia_bd.assert_not_called()


def test_unit_rol_actualizar_validacion_falla_sin_abrir_bd(mocker):
    """Unitaria: Verifica que actualizar también ejecute __validar_datos antes de abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad")

    with pytest.raises(Exception, match="Validación: El nombre del rol debe tener al menos 2 caracteres."):
        Rol.actualizar(2, "X", "Descripción válida", 1, "12345678")

    with pytest.raises(Exception, match="Validación: El nombre del rol es demasiado largo"):
        Rol.actualizar(2, "R" * 51, "Descripción válida", 1, "12345678")

    with pytest.raises(Exception, match="Validación: La descripción excede el límite de 100 caracteres."):
        Rol.actualizar(2, "Supervisor", "D" * 101, 1, "12345678")

    espia_bd.assert_not_called()


# ==============================================================================
# PRUEBAS UNITARIAS: OPERACIONES DE ESCRITURA (GUARDAR)
# ==============================================================================

def test_unit_rol_guardar_exitoso_y_normalizacion_strip(mocker):
    """Unitaria: Verifica inserción, limpieza .strip(), bitácora, commit y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Rol.guardar("  Gerente  ", "  Acceso total al módulo financiero  ", 1, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO t_rol (nombre_rol, descripcion_rol, estatus) VALUES (%s, %s, %s)",
        ("Gerente", "Acceso total al módulo financiero", 1)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=1, cod_modulo=27)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


@pytest.mark.parametrize(
    "nombre_valido, descripcion_valida",
    [
        ("QA", ""),           # Límite inferior nombre (2) y descripción vacía
        ("R" * 50, "D" * 100) # Límite superior exacto nombre (50) y descripción (100)
    ]
)
def test_unit_rol_guardar_valores_limite_validos(mocker, nombre_valido, descripcion_valida):
    """Unitaria (Valores límite válidos): Acepta exactamente 2/50 chars en nombre y 0/100 en descripción."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    resultado = Rol.guardar(nombre_valido, descripcion_valida, 1, "12345678")

    assert resultado is True
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_rol_guardar_duplicado_mysql_1062(mocker):
    """Unitaria: Captura error 1062, no hace commit ni bitácora, y cierra cursor y conexión."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Duplicate entry", errno=1062)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="El rol 'Supervisor' ya se encuentra registrado."):
        Rol.guardar("Supervisor", "Control de operaciones", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_rol_guardar_error_bd_general(mocker):
    """Unitaria: Captura error MySQL distinto a 1062 y libera recursos en finally."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Lost connection", errno=2013)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="Error en la base de datos:"):
        Rol.guardar("Auditor", "Solo lectura", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: ACTUALIZACIÓN DE ROLES
# ==============================================================================

def test_unit_rol_actualizar_exitoso(mocker):
    """Unitaria: Verifica actualización con .strip(), bitácora, commit y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Rol.actualizar(2, "  Supervisor Senior  ", "  Control avanzado  ", 1, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE t_rol SET nombre_rol=%s, descripcion_rol=%s, estatus=%s WHERE cod_rol=%s",
        ("Supervisor Senior", "Control avanzado", 1, 2)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=27)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_rol_actualizar_duplicado_mysql_1062(mocker):
    """Unitaria: Captura error 1062 al actualizar a un nombre ya existente."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Duplicate entry", errno=1062)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="El rol 'Administrador' ya existe, intente con otro nombre."):
        Rol.actualizar(2, "Administrador", "Desc", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_rol_actualizar_error_bd_general(mocker):
    """Unitaria: Captura error SQL distinto de 1062 al actualizar y cierra recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Syntax or DB error", errno=1054)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="Error al actualizar:"):
        Rol.actualizar(2, "Vendedor", "Ventas generales", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: ELIMINACIÓN LÓGICA Y CONSULTA DE ROLES
# ==============================================================================

def test_unit_rol_eliminar_logico_exitoso(mocker):
    """Unitaria: Verifica borrado lógico (estatus=0), bitácora, commit y cierre."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Rol.eliminar(2, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE t_rol SET estatus = 0 WHERE cod_rol = %s",
        (2,)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=4, cod_modulo=27)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_rol_eliminar_error_bd_retorna_false(mocker):
    """Unitaria: Verifica retorno False, sin commit ni bitácora, y cierre de recursos si falla SQL."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Foreign key constraint", errno=1451)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Rol.eliminar(2, "12345678")

    assert resultado is False
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_rol_obtener_todos_exitoso(mocker):
    """Unitaria: Verifica lista de roles activos, cursor dictionary=True y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()

    roles_ficticios = [
        {"cod_rol": 1, "nombre_rol": "Administrador", "descripcion_rol": "Admin total", "estatus": 1}
    ]
    mock_cursor.fetchall.return_value = roles_ficticios
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Rol.obtener_todos()

    assert resultado == roles_ficticios
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM t_rol WHERE estatus = 1 ORDER BY cod_rol ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_rol_obtener_todos_vacio(mocker):
    """Unitaria: Verifica que devuelva lista vacía cuando no hay roles activos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = []
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Rol.obtener_todos()

    assert resultado == []
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()