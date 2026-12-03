from datetime import date, datetime
from decimal import Decimal
import pytest
from models.pagos import Pagos
from models.db import ConexionBD
from models.bitacora import Bitacora


# ==============================================================================
# PRUEBAS UNITARIAS: CONSTRUCTOR Y GETTERS (MODELO PAGOS)
# ==============================================================================

def test_unit_pagos_inicializacion_completa_y_getters():
    """Unitaria: Verifica el mapeo completo de atributos privados y todos los getters."""
    data = {
        "cod_pagos": 10,
        "monto_pago": "250.75",
        "cod_cuentas": 5,
        "cod_cuota": 2,
        "descripcion": "Abono parcial",
        "cod_moneda": 1,
        "cod_metodo": "3",
        "referencia": "REF-7788",
        "cod_banco": 2,
        "cod_mon_digital": None,
        "saldo_actual": "500.25",
    }

    pago = Pagos(data)

    assert pago.cod_pagos == 10
    assert pago.monto_pago == 250.75
    assert pago.cod_cuentas == 5
    assert pago.cod_cuota == 2
    assert pago.descripcion == "Abono parcial"
    assert pago.cod_moneda == 1
    assert pago.cod_metodo == "3"
    assert pago.referencia == "REF-7788"
    assert pago.cod_banco == 2
    assert pago.cod_mon_digital is None
    assert pago.saldo_actual == 500.25


def test_unit_pagos_inicializacion_por_defecto_y_fallback_monto_abonado():
    """Unitaria: Verifica valores por defecto y fallback de monto_pago a monto_abonado."""
    pago_vacio = Pagos()
    assert pago_vacio.monto_pago == 0.0
    assert pago_vacio.saldo_actual == 0.0
    assert pago_vacio.cod_cuota is None
    assert pago_vacio.descripcion == ""
    assert pago_vacio.referencia == ""
    assert pago_vacio.cod_moneda is None

    pago_fallback = Pagos({"monto_pago": "", "monto_abonado": "120.50", "cod_banco": "", "cod_cuota": ""})
    assert pago_fallback.monto_pago == 120.50
    assert pago_fallback.cod_banco is None
    assert pago_fallback.cod_cuota is None


# ==============================================================================
# PRUEBAS UNITARIAS: TASA DE CAMBIO Y CONVERSIÓN A USD
# ==============================================================================

def test_unit_pagos_obtener_tasa_exitoso_y_error(mocker):
    """Unitaria: Verifica obtención de última tasa y retorno None ante fallo de BD o conexión."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    tasa_ficticia = {"valor": Decimal("45.50"), "fecha": "2026-11-19"}
    mock_cursor.fetchone.return_value = tasa_ficticia
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    assert Pagos.obtener_tasa() == tasa_ficticia
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()

    # Caso de excepción en consulta
    mock_cursor.execute.side_effect = Exception("Error BD tasa")
    assert Pagos.obtener_tasa() is None

    # Caso de excepción al abrir conexión (finally con cursor=None, conexion=None)
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.obtener_tasa() is None


@pytest.mark.parametrize(
    "cod_moneda, row, esperado",
    [
        (None, None, False),
        (1, None, False),
        (1, {"nombre_moneda": "Dólar", "simbolo": "$"}, False),
        (2, {"nombre_moneda": "Bolívar", "simbolo": "Bs"}, True),
        (3, {"nombre_moneda": "Moneda Local", "simbolo": "VES"}, True),
        (4, {"nombre_moneda": "Bolivar Digital", "simbolo": ""}, True),
    ]
)
def test_unit_pagos_moneda_es_bolivar(mocker, cod_moneda, row, esperado):
    """Unitaria: Verifica detección correcta de monedas en bolívares."""
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = row

    assert Pagos.moneda_es_bolivar(cod_moneda, mock_cursor) is esperado
    if not cod_moneda:
        mock_cursor.execute.assert_not_called()


def test_unit_pagos_convertir_a_usd_moneda_extranjera_y_bolivar(mocker):
    """Unitaria: Verifica conversión directa en USD y conversión dividida por tasa en Bs."""
    mock_cursor = mocker.MagicMock()

    # Caso 1: USD (no es bolívar)
    mock_cursor.fetchone.return_value = {"nombre_moneda": "Dólar", "simbolo": "$"}
    monto_usd, tasa = Pagos.convertir_a_usd(150, 1, mock_cursor)
    assert (monto_usd, tasa) == (150.0, None)

    # Caso 2: Bolívar con tasa válida
    mock_cursor.fetchone.side_effect = [
        {"nombre_moneda": "Bolívar", "simbolo": "Bs"},
        {"valor": Decimal("50.00")}
    ]
    monto_usd, tasa = Pagos.convertir_a_usd(5000, 2, mock_cursor)
    assert monto_usd == 100.0
    assert tasa == 50.0


@pytest.mark.parametrize("tasa_row, mensaje", [
    (None, "No existe una tasa de cambio registrada."),
    ({"valor": None}, "No existe una tasa de cambio registrada."),
    ({"valor": 0}, "No existe una tasa de cambio registrada."),
    ({"valor": -10}, "La tasa de cambio registrada no es válida."),
])
def test_unit_pagos_convertir_a_usd_tasa_inexistente_o_invalida_falla(mocker, tasa_row, mensaje):
    """Unitaria (Valores límite): Lanza ValueError si no hay tasa o si la tasa es <= 0."""
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {"nombre_moneda": "Bolívar", "simbolo": "Bs"},
        tasa_row
    ]

    with pytest.raises(ValueError, match=mensaje):
        Pagos.convertir_a_usd(1000, 2, mock_cursor)


# ==============================================================================
# PRUEBAS UNITARIAS: PROCESAR ABONO (TRANSACCIÓN, CUOTAS, VALIDACIONES Y ROLLBACK)
# ==============================================================================

def test_unit_pagos_procesar_abono_cuenta_no_existe(mocker):
    """Unitaria: Rechaza abono si la cuenta por cobrar no existe."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    pago = Pagos({"cod_cuentas": 999, "monto_pago": 100, "cod_metodo": "2"})
    resultado = pago.procesar_abono("V-Admin")

    assert resultado == {"status": False, "error": "La cuenta por cobrar no existe."}
    mock_conexion.commit.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_pagos_procesar_abono_cuenta_no_pendiente_o_saldada(mocker):
    """Unitaria: Rechaza abono si la cuenta no está 'pendiente' o tiene saldo <= 0."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    # Estado no pendiente
    mock_cursor.fetchone.return_value = {"cod_cuentas": 1, "estado": "Pagado", "deuda": 100, "cedula_cliente": "V-123"}
    res1 = Pagos({"cod_cuentas": 1}).procesar_abono("V-Admin")
    assert res1 == {"status": False, "error": "La cuenta seleccionada no tiene una deuda pendiente."}

    # Saldo <= 0
    mock_cursor.fetchone.return_value = {"cod_cuentas": 1, "estado": "Pendiente", "deuda": 0, "cedula_cliente": "V-123"}
    res2 = Pagos({"cod_cuentas": 1}).procesar_abono("V-Admin")
    assert res2 == {"status": False, "error": "La cuenta seleccionada ya está pagada."}


def test_unit_pagos_procesar_abono_falla_validacion_externa(mocker):
    """Unitaria: Retorna error si validar_abono_pago retorna status False."""
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": False, "error": "Referencia requerida"})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {"cod_cuentas": 1, "estado": "Pendiente", "deuda": 500, "cedula_cliente": "V-123"}
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    res = Pagos({"cod_cuentas": 1, "monto_pago": 100, "cod_metodo": "3"}).procesar_abono("V-Admin")

    assert res == {"status": False, "error": "Referencia requerida"}
    mock_conexion.commit.assert_not_called()


def test_unit_pagos_procesar_abono_monto_cero_o_excede_deuda(mocker):
    """Unitaria (Valores límite): Rechaza monto <= 0 o mayor al saldo pendiente."""
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    # Monto <= 0
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 1, "estado": "Pendiente", "deuda": 500, "cedula_cliente": "V-123"}]
    res_cero = Pagos({"cod_cuentas": 1, "monto_pago": 0, "cod_metodo": "2"}).procesar_abono("V-Admin")
    assert res_cero == {"status": False, "error": "El monto convertido a USD debe ser mayor a cero."}

    # Monto excede deuda
    mock_cursor.fetchone.side_effect = [{"cod_cuentas": 1, "estado": "Pendiente", "deuda": 100, "cedula_cliente": "V-123"}]
    res_exceso = Pagos({"cod_cuentas": 1, "monto_pago": 150, "cod_metodo": "2"}).procesar_abono("V-Admin")
    assert res_exceso["status"] is False
    assert "la deuda pendiente es $100.00 USD" in res_exceso["error"]
    mock_conexion.commit.assert_not_called()


def test_unit_pagos_procesar_abono_efectivo_liquida_cuenta_y_cuotas_exitoso(mocker):
    """Unitaria: Abono en efectivo USD salda cuotas FIFO, limpia referencia, marca 'Pagado' y hace commit."""
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 1, "estado": "Pendiente", "deuda": Decimal("300.00"), "cedula_cliente": "V-111"},
        {"nombre_moneda": "Dólar", "simbolo": "$"}
    ]
    mock_cursor.fetchall.return_value = [
        {"cod_cuota": 10, "numero_cuota": 1, "monto_cuota": Decimal("150.00"), "monto_pagado": Decimal("0.00")},
        {"cod_cuota": 11, "numero_cuota": 2, "monto_cuota": Decimal("150.00"), "monto_pagado": Decimal("0.00")},
    ]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[101, 201])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    pago = Pagos({
        "cod_cuentas": 1,
        "monto_pago": 300,
        "cod_moneda": 1,
        "cod_metodo": Pagos.METODO_EFECTIVO,
        "referencia": "NO-DEBE-GUARDARSE",
        "descripcion": ""
    })
    res = pago.procesar_abono("V-Admin")

    assert res == {
        "status": True,
        "message": "Abono registrado correctamente (Cuota #1, Cuota #2).",
        "cod_pagos": 101,
        "monto_usd": 300.0,
        "nuevo_saldo": 0.0,
        "saldo_restante": 0.0,
        "cedula_cliente": "V-111",
        "tasa": None,
    }
    pago_call = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO pago_cuentas" in c.args[0]][0]
    assert pago_call.args[1][1] is None
    det_call = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO det_pago" in c.args[0]][0]
    assert det_call.args[1][1] == "Abono de cuenta"
    cuota_det_calls = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO pago_cuota_detalle" in c.args[0]]
    assert len(cuota_det_calls) == 2
    assert cuota_det_calls[0].args[1] == (101, 10, 150.0)
    assert cuota_det_calls[1].args[1] == (101, 11, 150.0)

    upd_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE cuentas_por_cobrar" in c.args[0]][0]
    assert upd_call.args[1] == (0.0, "Pagado", 1)
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=1, cod_modulo=15)
    mock_conexion.commit.assert_called_once()


def test_unit_pagos_procesar_abono_descripcion_propia_cuota_saldada_y_break(mocker):
    """Unitaria: Conserva descripción en USD, salta cuota con saldo_c<=0 y corta bucle cuando restante<=0."""
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 1, "estado": "Pendiente", "deuda": Decimal("400.00"), "cedula_cliente": "V-111"},
        {"nombre_moneda": "Dólar", "simbolo": "$"}
    ]
    mock_cursor.fetchall.return_value = [
        {"cod_cuota": 1, "numero_cuota": 1, "monto_cuota": Decimal("100.00"), "monto_pagado": Decimal("100.00")},
        {"cod_cuota": 2, "numero_cuota": 2, "monto_cuota": Decimal("150.00"), "monto_pagado": Decimal("0.00")},
        {"cod_cuota": 3, "numero_cuota": 3, "monto_cuota": Decimal("150.00"), "monto_pagado": Decimal("0.00")},
    ]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[105, 205])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    pago = Pagos({
        "cod_cuentas": 1,
        "monto_pago": 150,
        "cod_moneda": 1,
        "cod_metodo": Pagos.METODO_EFECTIVO,
        "descripcion": "Abono directo USD"
    })
    res = pago.procesar_abono("V-Admin")

    assert res["status"] is True
    assert res["message"] == "Abono registrado correctamente (Cuota #2)."
    assert res["nuevo_saldo"] == 250.0

    det_call = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO det_pago" in c.args[0]][0]
    assert det_call.args[1][1] == "Abono directo USD"
    cuota_det_calls = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO pago_cuota_detalle" in c.args[0]]
    assert len(cuota_det_calls) == 1
    assert cuota_det_calls[0].args[1] == (105, 2, 150.0)


def test_unit_pagos_procesar_abono_bancario_en_bolivares_parcial_con_cuota(mocker):
    """Unitaria: Abono bancario en Bs convierte a USD con tasa, aplica cuota parcial, inserta det_banco y deja 'Pendiente'."""
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 2, "estado": "Pendiente", "deuda": Decimal("300.00"), "cedula_cliente": "V-222"},
        {"nombre_moneda": "Bolívar", "simbolo": "Bs"},
        {"valor": Decimal("50.00")}
    ]
    mock_cursor.fetchall.return_value = [
        {"cod_cuota": 20, "numero_cuota": 2, "monto_cuota": Decimal("150.00"), "monto_pagado": Decimal("0.00")}
    ]
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[102, 202])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    pago = Pagos({
        "cod_cuentas": 2,
        "cod_cuota": 20,
        "monto_pago": 5000,
        "cod_moneda": 2,
        "cod_metodo": Pagos.METODO_PAGO_MOVIL,
        "cod_banco": 4,
        "referencia": "PM-5566",
        "descripcion": "Pago parcial"
    })
    res = pago.procesar_abono("V-Admin")

    assert res == {
        "status": True,
        "message": "Abono registrado correctamente (Cuota #2).",
        "cod_pagos": 102,
        "monto_usd": 100.0,
        "nuevo_saldo": 200.0,
        "saldo_restante": 200.0,
        "cedula_cliente": "V-222",
        "tasa": 50.0,
    }
    banco_call = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO det_banco" in c.args[0]][0]
    assert banco_call.args[1] == (5000.0, "PM-5566", 4, 202)
    upd_cuota_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE cuotas" in c.args[0]][0]
    assert upd_cuota_call.args[1] == (100.0, "Parcial", "Parcial", 20)
    upd_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE cuentas_por_cobrar" in c.args[0]][0]
    assert upd_call.args[1] == (200.0, "Pendiente", 2)
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=1, cod_modulo=15)
    mock_conexion.commit.assert_called_once()


def test_unit_pagos_procesar_abono_digital_exitoso(mocker):
    """Unitaria: Abono digital fuerza cod_moneda=None en det_pago e inserta det_nom_digital."""
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {"cod_cuentas": 3, "estado": "Pendiente", "deuda": Decimal("500.00"), "cedula_cliente": "V-333"},
        {"nombre_moneda": "Dólar", "simbolo": "$"}
    ]
    mock_cursor.fetchall.return_value = []
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[103, 203])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    pago = Pagos({
        "cod_cuentas": 3,
        "monto_pago": 200,
        "cod_moneda": 1,
        "cod_metodo": Pagos.METODO_ZELLE,
        "cod_mon_digital": 2,
        "referencia": "ZLL-99"
    })
    res = pago.procesar_abono("V-Admin")

    assert res["status"] is True
    assert res["cedula_cliente"] == "V-333"
    det_call = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO det_pago" in c.args[0]][0]
    assert det_call.args[1][4] is None
    dig_call = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO det_nom_digital" in c.args[0]][0]
    assert dig_call.args[1] == (200.0, "ZLL-99", 2, 203)
    mock_conexion.commit.assert_called_once()


@pytest.mark.parametrize(
    "extra_data, error_esperado",
    [
        ({"cod_metodo": Pagos.METODO_ZELLE, "cod_mon_digital": None}, "Debe seleccionar la moneda/plataforma digital."),
        ({"cod_metodo": Pagos.METODO_TRANSFERENCIA, "cod_banco": None}, "Debe seleccionar el banco."),
        ({"cod_metodo": "99"}, "Método de pago no reconocido: 99"),
    ]
)
def test_unit_pagos_procesar_abono_errores_metodo_hacen_rollback(mocker, extra_data, error_esperado):
    """Unitaria: Verifica rollback() y cierre de recursos ante faltante de banco/digital o método inválido."""
    mocker.patch("utils.validaciones_pagos.validar_abono_pago", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {"cod_cuentas": 1, "estado": "Pendiente", "deuda": 500, "cedula_cliente": "V-123"}
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[1, 2])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    data = {"cod_cuentas": 1, "monto_pago": 100, **extra_data}
    res = Pagos(data).procesar_abono("V-Admin")

    assert res == {"status": False, "error": error_esperado}
    mock_conexion.rollback.assert_called_once()
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_pagos_procesar_abono_error_al_abrir_conexion(mocker):
    """Unitaria: Cubre except/finally cuando obtener_conexion falla antes de crear cursor/conexión."""
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión BD"))

    res = Pagos({"cod_cuentas": 1, "monto_pago": 100}).procesar_abono("V-Admin")
    assert res == {"status": False, "error": "Sin conexión BD"}


# ==============================================================================
# PRUEBAS UNITARIAS: ANULACIÓN DE PAGO
# ==============================================================================

def test_unit_pagos_anular_no_encontrado_o_ya_anulado(mocker):
    """Unitaria: Retorna False sin hacer commit si el pago no existe o ya estaba anulado."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    mock_cursor.fetchone.return_value = None
    assert Pagos.anular(999, "V-Admin", "Error") is False

    mock_cursor.fetchone.return_value = {"cod_pagos": 1, "estado": "Anulado"}
    assert Pagos.anular(1, "V-Admin", "Doble") is False

    mock_conexion.commit.assert_not_called()
    assert mock_cursor.close.call_count == 2
    assert mock_conexion.close.call_count == 2


def test_unit_pagos_anular_exitoso_restaura_deuda_sin_anular_venta(mocker):
    """Unitaria: Restaura deuda (tope deuda_total), pasa cuenta a 'Pendiente' sin anular venta y registra bitácora."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {
        "cod_pagos": 10,
        "cod_cuentas": 5,
        "monto_abonado": Decimal("300.00"),
        "estado": "Procesado",
        "deuda": Decimal("800.00"),
        "deuda_total": Decimal("1000.00"),
        "cod_venta": 20,
        "cedula_cliente": "V-1234",
    }
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Pagos.anular(10, "V-Admin", None)

    assert resultado == {"status": True, "cedula_cliente": "V-1234", "nuevo_saldo": 1000.0}
    mock_cursor.execute.assert_any_call("UPDATE pago_cuentas SET estado = 'Anulado' WHERE cod_pagos = %s", (10,))
    motivo_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE det_pago" in c.args[0]][0]
    assert motivo_call.args[1] == ("Sin motivo especificado", 10)
    mock_cursor.execute.assert_any_call(
        "UPDATE cuentas_por_cobrar SET deuda = %s, estado = %s WHERE cod_cuentas = %s",
        (1000.0, "Pendiente", 5)
    )
    sqls = [c.args[0] for c in mock_cursor.execute.call_args_list]
    assert not any("UPDATE ventas" in s or "UPDATE vehiculo" in s for s in sqls)
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=4, cod_modulo=15)
    mock_conexion.commit.assert_called_once()


def test_unit_pagos_anular_saldo_cero_y_error_rollback(mocker):
    """Unitaria: Mantiene cuenta 'Pagado' si nuevo_saldo <= 0, y hace rollback ante error SQL o de conexión."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {
        "cod_pagos": 11, "cod_cuentas": 6, "monto_abonado": 0,
        "estado": "Procesado", "deuda": 0, "deuda_total": 500,
        "cod_venta": 21, "cedula_cliente": "V-555"
    }
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    res = Pagos.anular(11, "V-Admin", "Ajuste")
    assert res == {"status": True, "cedula_cliente": "V-555", "nuevo_saldo": 0.0}
    mock_cursor.execute.assert_any_call(
        "UPDATE cuentas_por_cobrar SET deuda = %s, estado = %s WHERE cod_cuentas = %s",
        (0.0, "Pagado", 6)
    )

    # Fallo SQL -> rollback y False
    mock_conexion.reset_mock()
    mock_cursor.execute.side_effect = Exception("Deadlock")
    assert Pagos.anular(11, "V-Admin", "Ajuste") is False
    mock_conexion.rollback.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()

    # Fallo al abrir conexión
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.anular(11, "V-Admin", "Ajuste") is False


# ==============================================================================
# PRUEBAS UNITARIAS: COMPROBANTE DE PAGO (OBTENER DATOS FACTURA)
# ==============================================================================

def test_unit_pagos_obtener_datos_factura_procesado_bancario_exitoso(mocker):
    """Unitaria: Arma comprobante bancario con cuotas aplicadas, calcula saldo_antes y cierra ambas BD."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    pago_row = {
        "cod_pagos": 1, "cod_cuentas": 10, "cedula_cliente": "V-1234",
        "monto_abonado": Decimal("200.00"), "deuda_total": Decimal("1000.00"),
        "saldo_pendiente": Decimal("300.00"), "precio": Decimal("1000.00"),
        "estado_pago": "Procesado",
        "nombre_moneda": "Dólar", "simbolo": "$",
        "nombre_metodo": "Transferencia",
        "referencia_banco": "BNC-001", "monto_banco": Decimal("200.00"),
    }
    cuotas_aplicadas = [{"numero_cuota": 1, "monto_aplicado": Decimal("200.00"), "estado": "Pagada"}]
    mock_cursor.fetchone.side_effect = [pago_row, {"total_pagado": Decimal("700.00")}]
    mock_cursor.fetchall.return_value = cuotas_aplicadas
    mock_cursor_seg.fetchone.return_value = {"cedula_usuario": "V-1234", "nombre": "Ana", "apellido": "López"}

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    res = Pagos.obtener_datos_factura(1)

    assert res["pago"]["saldo_antes"] == 500.0
    assert res["pago"]["saldo_pendiente"] == 300.0
    assert res["pago"]["total_pagado"] == 700.0
    assert res["pago"]["referencia"] == "BNC-001"
    assert res["pago"]["monto_recibido"] == 200.0
    assert res["pago"]["moneda"] == "Dólar"
    assert res["cliente"]["nombre"] == "Ana"
    assert res["cuotas_aplicadas"] == cuotas_aplicadas

    mock_cursor_seg.close.assert_called_once()
    mock_conexion_seg.close.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_pagos_obtener_datos_factura_anulado_digital_y_cliente_fallback(mocker):
    """Unitaria: Verifica pago anulado, moneda digital y cliente respaldo 'no disponible'."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    pago_row = {
        "cod_pagos": 2, "cod_cuentas": 11, "cedula_cliente": "V-0000",
        "monto_abonado": Decimal("100.00"), "deuda_total": Decimal("500.00"),
        "saldo_pendiente": Decimal("400.00"), "precio": None,
        "estado_pago": "Anulado",
        "nombre_digital": "Zelle", "simbolo_digital": "ZLL",
        "nombre_metodo": "Zelle",
        "referencia_digital": "Z-77", "monto_digital": Decimal("100.00"),
    }
    mock_cursor.fetchone.side_effect = [pago_row, None]
    mock_cursor.fetchall.return_value = []
    mock_cursor_seg.fetchone.return_value = None

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    res = Pagos.obtener_datos_factura(2)

    assert res["pago"]["saldo_antes"] == 400.0
    assert res["pago"]["moneda"] == "Zelle"
    assert res["pago"]["simbolo_moneda"] == "ZLL"
    assert res["pago"]["referencia"] == "Z-77"
    assert res["pago"]["monto_recibido"] == 100.0
    assert res["pago"]["total_pagado"] == 0.0
    assert res["cliente"]["nombre"] == "Cliente"
    assert res["cliente"]["apellido"] == "no disponible"
    assert res["cuotas_aplicadas"] == []


def test_unit_pagos_obtener_datos_factura_efectivo_y_error_seguridad(mocker):
    """Unitaria: Cubre pago efectivo (monto_recibido = monto_pago) y fallo al consultar BD de seguridad."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    pago_efectivo = {
        "cod_pagos": 3, "cod_cuentas": 12, "cedula_cliente": "V-1111",
        "monto_abonado": Decimal("250.00"), "deuda_total": Decimal("500.00"),
        "saldo_pendiente": Decimal("250.00"), "precio": Decimal("500.00"),
        "estado_pago": "Procesado", "nombre_moneda": "Dólar", "simbolo": "$",
        "nombre_metodo": "Efectivo", "monto_banco": None, "monto_digital": None,
    }
    mock_cursor.fetchone.side_effect = [pago_efectivo, {"total_pagado": Decimal("250.00")}]
    mock_cursor.fetchall.return_value = []
    mock_cursor_seg.fetchone.return_value = {"cedula_usuario": "V-1111", "nombre": "Luis", "apellido": "Pérez"}

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    res = Pagos.obtener_datos_factura(3)
    assert res["pago"]["monto_recibido"] == 250.0
    assert res["pago"]["referencia"] == "N/D"

    # Fallo en consulta de seguridad con recursos abiertos
    mock_cursor.fetchone.side_effect = [pago_efectivo, {"total_pagado": Decimal("250.00")}]
    mock_cursor_seg.execute.side_effect = Exception("Error BD seguridad")
    assert Pagos.obtener_datos_factura(3) is None
    assert mock_cursor_seg.close.call_count == 2
    assert mock_conexion_seg.close.call_count == 2


def test_unit_pagos_obtener_datos_factura_no_existe_y_error_bd(mocker):
    """Unitaria: Retorna None si pago no existe o falla SQL/conexión sin abrir BD seguridad."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_seg = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad")

    assert Pagos.obtener_datos_factura(999) is None
    mock_seg.assert_not_called()

    mock_cursor.execute.side_effect = Exception("Error SQL")
    assert Pagos.obtener_datos_factura(1) is None

    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.obtener_datos_factura(1) is None


# ==============================================================================
# PRUEBAS UNITARIAS: CONSULTAS DE CUOTAS Y LISTADOS (CLIENTE Y ADMIN)
# ==============================================================================

def test_unit_pagos_obtener_cuotas_por_cuenta_exitoso_fechas_none_y_errores(mocker):
    """Unitaria: Formatea fechas/montos, tolera fechas en None, retorna None si no existe o falla BD."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    # Cuenta inexistente
    mock_cursor.fetchone.return_value = None
    assert Pagos.obtener_cuotas_por_cuenta(999) is None

    # Cuenta existente con cuotas (con fechas y con fechas None)
    mock_cursor.fetchone.return_value = {
        "cod_cuentas": 5,
        "cedula_cliente": "V-123",
        "placa": "AA11BB",
        "frecuencia_pago": None,
        "cantidad_cuotas": None,
    }
    mock_cursor.fetchall.return_value = [
        {
            "cod_cuota": 1,
            "cod_cuentas": 5,
            "numero_cuota": 1,
            "monto_cuota": Decimal("100.00"),
            "monto_pagado": Decimal("50.00"),
            "saldo_cuota": Decimal("50.00"),
            "fecha_vencimiento": date(2026, 12, 15),
            "fecha_pago": datetime(2026, 12, 1, 10, 30, 0),
            "estado": "Parcial",
        },
        {
            "cod_cuota": 2,
            "cod_cuentas": 5,
            "numero_cuota": 2,
            "monto_cuota": Decimal("100.00"),
            "monto_pagado": Decimal("0.00"),
            "saldo_cuota": Decimal("100.00"),
            "fecha_vencimiento": None,
            "fecha_pago": None,
            "estado": "Pendiente",
        }
    ]

    res = Pagos.obtener_cuotas_por_cuenta(5)

    assert res["exito"] is True
    assert res["frecuencia_pago"] == "Mensual"
    assert res["cantidad_cuotas"] == 1
    assert res["cuotas"][0]["monto_cuota"] == 100.0
    assert res["cuotas"][0]["saldo_cuota"] == 50.0
    assert res["cuotas"][0]["fecha_vencimiento"] == "2026-12-15"
    assert res["cuotas"][0]["fecha_pago"] == "2026-12-01 10:30:00"
    assert res["cuotas"][1]["fecha_vencimiento"] is None
    assert res["cuotas"][1]["fecha_pago"] is None

    # Error SQL
    mock_cursor.execute.side_effect = Exception("Error cuotas cuenta")
    assert Pagos.obtener_cuotas_por_cuenta(5) is None

    # Error al abrir conexión
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.obtener_cuotas_por_cuenta(5) is None


def test_unit_pagos_obtener_cuotas_cliente_y_error(mocker):
    """Unitaria: Retorna cuotas del cliente o lista vacía ante error de BD o conexión."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    cuotas = [{"cod_cuota": 1, "numero_cuota": 1}]
    mock_cursor.fetchall.return_value = cuotas
    assert Pagos.obtener_cuotas_cliente("V-123") == cuotas

    mock_cursor.execute.side_effect = Exception("Error cuotas")
    assert Pagos.obtener_cuotas_cliente("V-123") == []

    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.obtener_cuotas_cliente("V-123") == []


def test_unit_pagos_obtener_todas_cuotas_admin_todos_los_casos(mocker):
    """Unitaria: Enriquece cuotas admin, omite seguridad si está vacío y retorna [] ante errores."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_seg = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    # Caso 1: Lista vacía -> no abre seguridad
    mock_cursor.fetchall.return_value = []
    assert Pagos.obtener_todas_cuotas_admin() == []
    mock_seg.assert_not_called()

    # Caso 2: Con cuotas -> cruza nombres
    mock_cursor.fetchall.return_value = [
        {"cod_cuota": 1, "cedula_usuario": "V-111"},
        {"cod_cuota": 2, "cedula_usuario": "V-999"},
    ]
    mock_cursor_seg.fetchall.return_value = [
        {"cedula_usuario": "V-111", "nombre": "Luis", "apellido": "Sivira"}
    ]
    res = Pagos.obtener_todas_cuotas_admin()
    assert res[0]["nombre_cliente"] == "Luis Sivira"
    assert res[1]["nombre_cliente"] == "Cliente"
    mock_cursor_seg.close.assert_called_once()
    mock_conexion_seg.close.assert_called_once()

    # Caso 3: Error al consultar seguridad
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", side_effect=Exception("Error seguridad"))
    assert Pagos.obtener_todas_cuotas_admin() == []

    # Caso 4: Error al abrir conexión principal
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.obtener_todas_cuotas_admin() == []


def test_unit_pagos_obtener_todos_cliente_exitoso_y_error(mocker):
    """Unitaria: Verifica listado por cliente con bitácora y retorno [] ante error."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    pagos_cliente = [{"cod_pagos": 1, "monto_abonado": 100}]
    mock_cursor.fetchall.return_value = pagos_cliente
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    assert Pagos.obtener_todos("V-12345") == pagos_cliente
    mock_bitacora.assert_called_once_with("V-12345", cod_accion=2, cod_modulo=15)

    mock_bitacora.reset_mock()
    mock_cursor.execute.side_effect = Exception("Fallo consulta")
    assert Pagos.obtener_todos("V-12345") == []
    mock_bitacora.assert_not_called()
    assert mock_cursor.close.call_count == 2
    assert mock_conexion.close.call_count == 2

    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.obtener_todos("V-12345") == []


def test_unit_pagos_obtener_deudas_pendientes(mocker):
    """Unitaria: Verifica consulta de deudas pendientes del cliente y cierre en finally."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    deudas = [{"cod_cuentas": 3, "placa": "ABC123", "saldo_pendiente": 400.0}]
    mock_cursor.fetchall.return_value = deudas
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    assert Pagos.obtener_deudas_pendientes("V-12345") == deudas
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()

    # Error al abrir conexión ejecuta finally con recursos en None
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=RuntimeError("Sin conexión"))
    with pytest.raises(RuntimeError, match="Sin conexión"):
        Pagos.obtener_deudas_pendientes("V-12345")


def test_unit_pagos_obtener_todos_admin_con_enriquecimiento_y_vacios(mocker):
    """Unitaria: Verifica listado admin con cruce de usuarios, sin ids_clientes, respaldos y errores."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_seg = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    # Caso 1: Sin pagos -> no abre BD seguridad
    mock_cursor.fetchall.return_value = []
    assert Pagos.obtener_todos_admin() == []
    mock_seg.assert_not_called()

    # Caso 2: Pagos sin cedula_usuario -> ids_clientes vacío, no abre BD seguridad
    pagos_sin_cedula = [{"cod_pagos": 9, "cedula_usuario": None}]
    mock_cursor.fetchall.return_value = pagos_sin_cedula
    assert Pagos.obtener_todos_admin() == pagos_sin_cedula
    mock_seg.assert_not_called()

    # Caso 3: Con pagos (uno encontrado en seguridad y otro no encontrado)
    mock_cursor.fetchall.return_value = [
        {"cod_pagos": 1, "cedula_usuario": "V-111"},
        {"cod_pagos": 2, "cedula_usuario": "V-999"},
    ]
    mock_cursor_seg.fetchall.return_value = [
        {"cedula_usuario": "V-111", "nombre": "Luis", "apellido": "Sivira", "telefono": "0414", "direccion": "Centro"}
    ]

    res = Pagos.obtener_todos_admin()

    assert len(res) == 2
    assert res[0]["nombre"] == "Luis"
    assert res[1]["nombre"] == "Sin Nombre"
    assert res[1]["telefono"] == "Sin Teléfono"
    mock_cursor_seg.close.assert_called_once()
    mock_conexion_seg.close.assert_called_once()

    # Caso 4: Error en seguridad (finally interno con None)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", side_effect=Exception("Error seguridad"))
    assert Pagos.obtener_todos_admin() == []

    # Caso 5: Error BD principal y error al abrir conexión principal
    mock_cursor.execute.side_effect = Exception("Error BD admin")
    assert Pagos.obtener_todos_admin() == []

    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Pagos.obtener_todos_admin() == []


def test_unit_pagos_obtener_todos_clientes(mocker):
    """Unitaria: Verifica consulta de clientes activos desde la BD de seguridad y finally seguro."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    clientes = [{"cedula_usuario": "V-111", "nombre": "Luis", "apellido": "Sivira"}]
    mock_cursor.fetchall.return_value = clientes
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    assert Pagos.obtener_todos_clientes() == clientes
    mock_cursor.execute.assert_called_once_with(
        "SELECT cedula_usuario, nombre, apellido FROM t_usuario WHERE estado = 1"
    )
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()

    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", side_effect=RuntimeError("Seguridad caída"))
    with pytest.raises(RuntimeError, match="Seguridad caída"):
        Pagos.obtener_todos_clientes()