import pytest
from mysql.connector import Error
from models.modulos import Modulo
from models.acciones import Accion
from models.db import ConexionBD
from models.bitacora import Bitacora


# ==============================================================================
# PRUEBAS UNITARIAS: MODELO MODULO (models/modulos.py)
# ==============================================================================

def test_unit_modulo_guardar_exitoso_y_strip(mocker):
    """Unitaria: Verifica inserción de módulo con .strip(), bitácora, commit y cierre."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Modulo.guardar("  Bancos  ", 1, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO t_modulo (nombre_modulo, estatus) VALUES (%s, %s)",
        ("Bancos", 1)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=1, cod_modulo=25)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_modulo_guardar_duplicado_1062_falla(mocker):
    """Unitaria: Captura error 1062, no hace commit ni bitácora, y cierra recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Duplicate entry", errno=1062)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="El módulo ya existe."):
        Modulo.guardar("Bancos", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_modulo_guardar_error_bd_general(mocker):
    """Unitaria: Captura error SQL distinto de 1062 al guardar módulo y cierra recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Connection lost", errno=2013)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="Error BD:"):
        Modulo.guardar("Seguridad", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_modulo_actualizar_exitoso(mocker):
    """Unitaria: Verifica actualización de módulo con .strip(), bitácora y commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Modulo.actualizar(1, "  Bancos Modificado  ", 1, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE t_modulo SET nombre_modulo=%s, estatus=%s WHERE cod_modulo=%s",
        ("Bancos Modificado", 1, 1)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=25)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_modulo_actualizar_error_bd_falla(mocker):
    """Unitaria: Captura error SQL al actualizar módulo y libera recursos en finally."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="SQL error", errno=1062)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="Error al actualizar:"):
        Modulo.actualizar(1, "Ventas", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_modulo_eliminar_logico_exitoso(mocker):
    """Unitaria: Verifica cambio de estatus a 0 en el módulo, bitácora y commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Modulo.eliminar(1, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE t_modulo SET estatus = 0 WHERE cod_modulo = %s",
        (1,)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=4, cod_modulo=25)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_modulo_eliminar_error_bd_retorna_false(mocker):
    """Unitaria: Retorna False si falla SQL al eliminar módulo y cierra recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="FK constraint", errno=1451)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Modulo.eliminar(1, "12345678")

    assert resultado is False
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_modulo_obtener_todos_exitoso_y_vacio(mocker):
    """Unitaria: Verifica listado ordenado de módulos, cursor dictionary=True y cierre."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    modulos_ficticios = [{"cod_modulo": 1, "nombre_modulo": "Bancos", "estatus": 1}]
    mock_cursor.fetchall.return_value = modulos_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Modulo.obtener_todos()

    assert resultado == modulos_ficticios
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM t_modulo ORDER BY cod_modulo ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()

    # Caso vacío
    mock_cursor.fetchall.return_value = []
    assert Modulo.obtener_todos() == []


# ==============================================================================
# PRUEBAS UNITARIAS: MODELO ACCION (models/acciones.py)
# ==============================================================================

def test_unit_accion_guardar_exitoso_y_strip(mocker):
    """Unitaria: Verifica inserción de acción con .strip(), bitácora, commit y cierre."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Accion.guardar("  p_leer  ", 1, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO t_acciones (nom_accion, estatus) VALUES (%s, %s)",
        ("p_leer", 1)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=1, cod_modulo=26)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_accion_guardar_duplicado_1062_y_error_bd_general(mocker):
    """Unitaria: Verifica captura de error 1062 y error SQL genérico al guardar acción."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    # Error 1062
    mock_cursor.execute.side_effect = Error(msg="Duplicate", errno=1062)
    with pytest.raises(Exception, match="La acción ya existe."):
        Accion.guardar("LEER", 1, "12345678")
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()

    # Error genérico
    mock_conexion.reset_mock()
    mock_cursor.execute.side_effect = Error(msg="Lost connection", errno=2013)
    with pytest.raises(Exception, match="Error BD:"):
        Accion.guardar("CREAR", 1, "12345678")
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_accion_actualizar_exitoso(mocker):
    """Unitaria: Verifica actualización de acción con .strip(), bitácora y commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Accion.actualizar(2, "  p_escribir  ", 1, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE t_acciones SET nom_accion=%s, estatus=%s WHERE cod_accion=%s",
        ("p_escribir", 1, 2)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=26)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_accion_actualizar_error_bd_falla(mocker):
    """Unitaria: Captura error SQL al actualizar acción, sin commit ni bitácora, y cierra."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Update failed", errno=1054)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="Error al actualizar:"):
        Accion.actualizar(2, "ACTUALIZAR", 1, "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_accion_eliminar_logico_exitoso(mocker):
    """Unitaria: Verifica desactivación lógica de acción (estatus=0), bitácora y commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Accion.eliminar(2, "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE t_acciones SET estatus = 0 WHERE cod_accion = %s",
        (2,)
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=4, cod_modulo=26)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_accion_eliminar_error_bd_retorna_false(mocker):
    """Unitaria: Retorna False ante Error MySQL al eliminar acción y cierra recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="FK constraint", errno=1451)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Accion.eliminar(2, "12345678")

    assert resultado is False
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_accion_obtener_todas_exitoso_y_vacio(mocker):
    """Unitaria: Verifica listado ordenado de acciones, cursor dictionary=True y cierre."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    acciones_ficticias = [{"cod_accion": 1, "nom_accion": "p_leer", "estatus": 1}]
    mock_cursor.fetchall.return_value = acciones_ficticias
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Accion.obtener_todas()

    assert resultado == acciones_ficticias
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM t_acciones ORDER BY cod_accion ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()

    # Caso vacío
    mock_cursor.fetchall.return_value = []
    assert Accion.obtener_todas() == []