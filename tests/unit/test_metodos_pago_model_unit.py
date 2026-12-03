import pytest
from mysql.connector import Error
from models.metodo import MetodoPago
from models.db import ConexionBD
from models.bitacora import Bitacora


# ==============================================================================
# PRUEBAS UNITARIAS: VALIDACIONES Y VALORES LÍMITE (MODELO METODOPAGO)
# ==============================================================================

@pytest.mark.parametrize("nombre_invalido", [None, "", "   ", "Z", " Z "])
def test_unit_metodo_guardar_nombre_invalido_falla_sin_abrir_bd(mocker, nombre_invalido):
    """Unitaria: Rechaza nombre None, vacío, espacios o < 2 caracteres sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(Exception, match="Validación: El nombre del método debe tener al menos 2 caracteres."):
        MetodoPago.guardar(nombre_invalido, 1, "Activo", "12345678")

    espia_bd.assert_not_called()


def test_unit_metodo_guardar_nombre_demasiado_largo_falla_sin_abrir_bd(mocker):
    """Unitaria (Valor límite > 50): Falla si el nombre supera 50 caracteres sin abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(Exception, match="Validación: El nombre del método es demasiado largo"):
        MetodoPago.guardar("M" * 51, 1, "Activo", "12345678")

    espia_bd.assert_not_called()


def test_unit_metodo_actualizar_validacion_falla_sin_abrir_bd(mocker):
    """Unitaria: Verifica validación en actualizar antes de abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(Exception, match="Validación: El nombre del método debe tener al menos 2 caracteres."):
        MetodoPago.actualizar(1, "X", 1, "Activo", "12345678")

    with pytest.raises(Exception, match="Validación: El nombre del método es demasiado largo"):
        MetodoPago.actualizar(1, "M" * 51, 1, "Activo", "12345678")

    espia_bd.assert_not_called()


# ==============================================================================
# PRUEBAS UNITARIAS: OPERACIONES CRUD (GUARDAR, ACTUALIZAR, ELIMINAR, CONSULTAR)
# ==============================================================================

def test_unit_metodo_guardar_exitoso_con_strip_y_bitacora(mocker):
    """Unitaria: Verifica inserción con .strip(), bitácora (módulo 29), commit y cierre."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = MetodoPago.guardar("  Zelle  ", 1, "Activo", "12345678")

    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "INSERT INTO metodo_pago (nombre_metodo, requiere_referencia, estado) VALUES (%s, %s, %s)",
        ("Zelle", 1, "Activo"),
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=1, cod_modulo=29)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


@pytest.mark.parametrize("nombre_limite", ["PM", "M" * 50])
def test_unit_metodo_guardar_valores_limite_validos(mocker, nombre_limite):
    """Unitaria (Valores límite válidos): Acepta exactamente 2 y 50 caracteres."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    assert MetodoPago.guardar(nombre_limite, 0, "Activo", "12345678") is True
    mock_conexion.commit.assert_called_once()


def test_unit_metodo_guardar_duplicado_1062_y_error_general(mocker):
    """Unitaria: Captura error 1062 y error SQL general al guardar método de pago."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    mock_cursor.execute.side_effect = Error(msg="Duplicate entry", errno=1062)
    with pytest.raises(Exception, match="ya se encuentra registrado"):
        MetodoPago.guardar("Zelle", 1, "Activo", "12345678")

    mock_cursor.execute.side_effect = Error(msg="Connection lost", errno=2013)
    with pytest.raises(Exception, match="Error en la base de datos:"):
        MetodoPago.guardar("Efectivo", 0, "Activo", "12345678")

    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()


def test_unit_metodo_actualizar_exitoso_y_errores(mocker):
    """Unitaria: Verifica UPDATE, bitácora (acción 3), error 1062 y error general."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = MetodoPago.actualizar(3, "  Pago Móvil  ", 1, "Activo", "12345678")
    assert resultado is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE metodo_pago SET nombre_metodo=%s, requiere_referencia=%s, estado=%s WHERE cod_metodo=%s",
        ("Pago Móvil", 1, "Activo", 3),
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=29)
    mock_conexion.commit.assert_called_once()

    mock_cursor.execute.side_effect = Error(msg="Duplicate", errno=1062)
    with pytest.raises(Exception, match="ya existe, intente con otro nombre"):
        MetodoPago.actualizar(3, "Zelle", 1, "Activo", "12345678")

    mock_cursor.execute.side_effect = Error(msg="Lost", errno=2006)
    with pytest.raises(Exception, match="Error al actualizar:"):
        MetodoPago.actualizar(3, "Binance", 1, "Activo", "12345678")


def test_unit_metodo_eliminar_exitoso_y_error(mocker):
    """Unitaria: Verifica desactivación lógica y retorno False ante Error SQL."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    assert MetodoPago.eliminar(4, "12345678") is True
    mock_cursor.execute.assert_called_once_with(
        "UPDATE metodo_pago SET estado = 'Inactivo' WHERE cod_metodo = %s",
        (4,),
    )
    mock_bitacora.assert_called_once_with("12345678", cod_accion=4, cod_modulo=29)
    mock_conexion.commit.assert_called_once()

    mock_cursor.execute.side_effect = Error(msg="DB error", errno=1205)
    assert MetodoPago.eliminar(4, "12345678") is False


def test_unit_metodo_obtener_todos_exitoso(mocker):
    """Unitaria: Verifica consulta SELECT * FROM metodo_pago ORDER BY cod_metodo ASC."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    datos = [{"cod_metodo": 1, "nombre_metodo": "Binance", "requiere_referencia": 1, "estado": "Activo"}]
    mock_cursor.fetchall.return_value = datos
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = MetodoPago.obtener_todos()

    assert resultado == datos
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.execute.assert_called_once_with("SELECT * FROM metodo_pago ORDER BY cod_metodo ASC")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()
