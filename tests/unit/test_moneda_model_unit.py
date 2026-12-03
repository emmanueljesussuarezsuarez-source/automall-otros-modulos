import pytest
from mysql.connector import Error
from models.monedas import Moneda
from models.db import ConexionBD
from models.bitacora import Bitacora


# ==============================================================================
# PRUEBAS UNITARIAS: VALIDACIONES Y VALORES LÍMITE (MONEDA Y MONEDA DIGITAL)
# ==============================================================================

@pytest.mark.parametrize("nombre_invalido", [None, "", "   ", "D", " D "])
def test_unit_moneda_validar_nombre_corto_falla_sin_abrir_bd(mocker, nombre_invalido):
    """Unitaria: Rechaza nombre None, vacío, espacios o < 2 chars sin abrir conexión a BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(ValueError, match="El nombre de la moneda debe tener al menos 2 caracteres."):
        Moneda.guardar(nombre_invalido, "$", "Activo", "12345678")

    espia_bd.assert_not_called()


def test_unit_moneda_validar_nombre_largo_falla_sin_abrir_bd(mocker):
    """Unitaria (Valor límite > 50): Falla si el nombre supera 50 caracteres."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(ValueError, match="El nombre de la moneda no puede superar los 50 caracteres."):
        Moneda.guardar("M" * 51, "$", "Activo", "12345678")

    espia_bd.assert_not_called()


def test_unit_moneda_validar_simbolo_largo_falla_sin_abrir_bd(mocker):
    """Unitaria (Valor límite > 10): Falla si el símbolo supera 10 caracteres."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(ValueError, match="El símbolo de la moneda no puede superar los 10 caracteres."):
        Moneda.guardar("Dólar", "S" * 11, "Activo", "12345678")

    espia_bd.assert_not_called()


@pytest.mark.parametrize("estado_invalido", ["", "ACTIVO", "Pendiente", None])
def test_unit_moneda_validar_estado_invalido_falla_sin_abrir_bd(mocker, estado_invalido):
    """Unitaria: Solo permite estados 'Activo' o 'Inactivo'."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(ValueError, match="El estado de la moneda no es válido."):
        Moneda.guardar("Dólar", "$", estado_invalido, "12345678")

    espia_bd.assert_not_called()


@pytest.mark.parametrize("nombre_invalido", [None, "", "   ", "B", " B "])
def test_unit_moneda_digital_validar_nombre_corto_falla_sin_abrir_bd(mocker, nombre_invalido):
    """Unitaria: Rechaza nombre digital inválido antes de abrir BD."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(ValueError, match="El nombre de la moneda digital debe tener al menos 2 caracteres."):
        Moneda.guardar_digital(nombre_invalido, "BTC", 1, "12345678")

    espia_bd.assert_not_called()


def test_unit_moneda_digital_validar_nombre_y_simbolo_largos(mocker):
    """Unitaria (Valores límite > 50 y > 30): Rechaza longitud excedida en moneda digital."""
    espia_bd = mocker.patch.object(ConexionBD, "obtener_conexion")

    with pytest.raises(ValueError, match="El nombre de la moneda digital no puede superar los 50 caracteres."):
        Moneda.guardar_digital("C" * 51, "BTC", 1, "12345678")

    with pytest.raises(ValueError, match="El símbolo digital no puede superar los 30 caracteres."):
        Moneda.guardar_digital("Bitcoin", "S" * 31, 1, "12345678")

    espia_bd.assert_not_called()


# ==============================================================================
# PRUEBAS UNITARIAS: MONEDA TRADICIONAL (CRUD)
# ==============================================================================

def test_unit_moneda_guardar_exitoso(mocker):
    """Unitaria: Calcula COALESCE(MAX)+1, inserta con .strip(), registra bitácora y hace commit."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = (4,)
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Moneda.guardar("  Euro  ", "  €  ", "Activo", "12345678")

    assert resultado is True
    assert mock_cursor.execute.call_count == 2
    _, params_insert = mock_cursor.execute.call_args_list[1][0]
    assert params_insert == (4, "Euro", "€", "Activo")
    mock_bitacora.assert_called_once_with("12345678", cod_accion=1, cod_modulo=31)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_moneda_guardar_duplicado_1062_y_rollback(mocker):
    """Unitaria: Error 1062 en INSERT hace rollback y lanza excepción descriptiva."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = (2,)
    mock_cursor.execute.side_effect = [None, Error(msg="Duplicate", errno=1062)]
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    with pytest.raises(Exception, match="ya se encuentra registrada"):
        Moneda.guardar("Dólar", "$", "Activo", "12345678")

    mock_conexion.rollback.assert_called_once()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_moneda_actualizar_exitoso_y_no_encontrada(mocker):
    """Unitaria: Actualiza moneda existente; si rowcount == 0 hace rollback y lanza excepción."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    mock_cursor.rowcount = 1
    assert Moneda.actualizar(1, "  Bolívar  ", "  Bs  ", "Activo", "12345678") is True
    mock_bitacora.assert_called_once_with("12345678", cod_accion=3, cod_modulo=31)
    mock_conexion.commit.assert_called_once()

    mock_cursor.rowcount = 0
    with pytest.raises(Exception, match="La moneda indicada no existe."):
        Moneda.actualizar(999, "Euro", "€", "Activo", "12345678")
    mock_conexion.rollback.assert_called_once()


def test_unit_moneda_eliminar_exitoso_y_no_encontrada(mocker):
    """Unitaria: Desactiva moneda existente y falla si rowcount == 0."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    mock_cursor.rowcount = 1
    assert Moneda.eliminar(2, "12345678") is True
    mock_bitacora.assert_called_once_with("12345678", cod_accion=4, cod_modulo=31)
    mock_conexion.commit.assert_called_once()

    mock_cursor.rowcount = 0
    with pytest.raises(Exception, match="La moneda indicada no existe."):
        Moneda.eliminar(999, "12345678")
    mock_conexion.rollback.assert_called_once()


def test_unit_moneda_obtener_todos_exitoso(mocker):
    """Unitaria: Consulta todas las monedas ordenadas por cod_moneda."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    monedas_fake = [{"cod_moneda": 1, "nombre_moneda": "Dólar", "simbolo": "$", "estado": "Activo"}]
    mock_cursor.fetchall.return_value = monedas_fake
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    assert Moneda.obtener_todos() == monedas_fake
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: MONEDAS DIGITALES (CRUD)
# ==============================================================================

def test_unit_moneda_digital_guardar_exitoso_y_duplicado(mocker):
    """Unitaria: Verifica inserción digital y captura de error 1062 con rollback."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = (3,)
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    assert Moneda.guardar_digital("  USDT  ", "  USDT  ", 1, "12345678") is True
    _, params_insert = mock_cursor.execute.call_args_list[1][0]
    assert params_insert == (3, "USDT", "USDT", 1)
    mock_bitacora.assert_called_once_with("12345678", cod_accion=1, cod_modulo=31)
    mock_conexion.commit.assert_called_once()

    mock_cursor.execute.side_effect = [None, Error(msg="Duplicate", errno=1062)]
    with pytest.raises(Exception, match="ya se encuentra registrada"):
        Moneda.guardar_digital("USDT", "USDT", 1, "12345678")
    mock_conexion.rollback.assert_called_once()


def test_unit_moneda_digital_actualizar_y_eliminar(mocker):
    """Unitaria: Verifica actualización y eliminación de moneda digital + validación de rowcount == 0."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    mock_cursor.rowcount = 1
    assert Moneda.actualizar_digital(1, "  Bitcoin  ", "BTC", 1, "12345678") is True
    assert Moneda.eliminar_digital(1, "12345678") is True
    assert mock_bitacora.call_count == 2

    mock_cursor.rowcount = 0
    with pytest.raises(Exception, match="La moneda digital indicada no existe."):
        Moneda.actualizar_digital(999, "Bitcoin", "BTC", 1, "12345678")
    with pytest.raises(Exception, match="La moneda digital indicada no existe."):
        Moneda.eliminar_digital(999, "12345678")


def test_unit_moneda_obtener_todas_digitales_exitoso(mocker):
    """Unitaria: Consulta todas las monedas digitales ordenadas por cod_mon_digital."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    digitales_fake = [{"cod_mon_digital": 1, "nombre_digital": "Zelle", "simbolo_digital": "ZLL", "estado": 1}]
    mock_cursor.fetchall.return_value = digitales_fake
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    assert Moneda.obtener_todas_digitales() == digitales_fake
    mock_conexion.cursor.assert_called_once_with(dictionary=True)
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()
