import pytest
from mysql.connector import Error
from models.bancos import Banco
from models.db import ConexionBD
from models.bitacora import Bitacora


# ==============================================================================
# PRUEBAS UNITARIAS: VALIDACIONES Y VALORES LÍMITE (MODELO BANCO)
# ==============================================================================

@pytest.mark.parametrize("nombre_invalido", [None, "", "   ", "A", " A "])
def test_unit_banco_guardar_nombre_invalido_falla_sin_abrir_bd(mocker, nombre_invalido):
    """Unitaria: Rechaza nombre None, vacío, solo espacios o < 2 caracteres sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(Exception, match="Validación: El nombre del banco debe tener al menos 2 caracteres."):
        Banco.guardar(nombre_invalido, "Activo", "12345678")

    espia_bd.assert_not_called()


def test_unit_banco_guardar_nombre_largo_falla_sin_abrir_bd(mocker):
    """Unitaria (Valor límite > 50): Falla si el nombre supera 50 caracteres sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(Exception, match="Validación: El nombre del banco es demasiado largo"):
        Banco.guardar("B" * 51, "Activo", "12345678")

    espia_bd.assert_not_called()


def test_unit_banco_actualizar_validacion_falla_sin_abrir_bd(mocker):
    """Unitaria: Verifica que actualizar valide nombre corto y largo antes de abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(Exception, match="Validación: El nombre del banco debe tener al menos 2 caracteres."):
        Banco.actualizar(1, "X", "Activo", "12345678")

    with pytest.raises(Exception, match="Validación: El nombre del banco es demasiado largo"):
        Banco.actualizar(1, "B" * 51, "Activo", "12345678")

    espia_bd.assert_not_called()


# ==============================================================================
# PRUEBAS UNITARIAS: OPERACIONES CRUD (GUARDAR, ACTUALIZAR, ELIMINAR, CONSULTAR)
# ==============================================================================

def test_unit_banco_guardar_exitoso_con_strip_y_bitacora(mocker):
    """Unitaria: Verifica inserción con .strip(), bitácora (módulo 30), commit y cierre."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Banco.guardar("  Banesco  ", "Activo", "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO banco (nombre_banco, estado) VALUES (%s, %s)",
        ("Banesco", "Activo"),
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=1, cod_modulo=30)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


@pytest.mark.parametrize("nombre_limite", ["BD", "B" * 50])
def test_unit_banco_guardar_valores_limite_validos(mocker, nombre_limite):
    """Unitaria (Valores límite válidos): Acepta exactamente 2 y 50 caracteres."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    assert Banco.guardar(nombre_limite, "Activo", "12345678") is True
    mock_conexion.commit.assert_called_once()


def test_unit_banco_guardar_duplicado_1062_falla(mocker):
    """Unitaria: Error MySQL 1062 lanza excepción de duplicado sin commit ni bitácora."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Duplicate entry", errno=1062)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="ya se encuentra registrado"):
        Banco.guardar("Banesco", "Activo", "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_banco_guardar_error_bd_general_falla(mocker):
    """Unitaria: Error MySQL distinto de 1062 lanza mensaje genérico de BD y cierra recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Error(msg="Connection lost", errno=2013)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="Error en la base de datos:"):
        Banco.guardar("Mercantil", "Activo", "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_banco_actualizar_exitoso(mocker):
    """Unitaria: Verifica UPDATE de banco con .strip(), bitácora (acción 3) y commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Banco.actualizar(2, "  Provincial  ", "Inactivo", "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE banco SET nombre_banco=%s, estado=%s WHERE cod_banco=%s",
        ("Provincial", "Inactivo", 2),
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=30)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_banco_actualizar_duplicado_1062_y_error_general(mocker):
    """Unitaria: Captura error 1062 y error general al actualizar banco."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    mock_cursor.execute.side_effect = Error(msg="Duplicate", errno=1062)
    with pytest.raises(Exception, match="ya existe, intente con otro nombre"):
        Banco.actualizar(2, "Banesco", "Activo", "12345678")

    mock_cursor.execute.side_effect = Error(msg="Timeout", errno=2006)
    with pytest.raises(Exception, match="Error al actualizar:"):
        Banco.actualizar(2, "Venezuela", "Activo", "12345678")


def test_unit_banco_eliminar_exitoso_y_error(mocker):
    """Unitaria: Verifica desactivación lógica de banco y retorno False ante Error SQL."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    assert Banco.eliminar(5, "12345678") is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE banco SET estado = 'Inactivo' WHERE cod_banco = %s",
        (5,),
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=4, cod_modulo=30)
    mock_conexion.commit.assert_called_once()

    mock_cursor.execute.side_effect = Error(msg="DB error", errno=1205)
    assert Banco.eliminar(5, "12345678") is False


def test_unit_banco_obtener_todos_exitoso(mocker):
    """Unitaria: Verifica consulta SELECT * FROM banco ORDER BY cod_banco ASC."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    bancos_fake = [{"cod_banco": 1, "nombre_banco": "Provincial", "estado": "Activo"}]
    mock_cursor.fetchall.return_value = bancos_fake
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Banco.obtener_todos()

    assert resultado == bancos_fake
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM banco ORDER BY cod_banco ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()
