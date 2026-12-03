from datetime import date, datetime, timedelta
from decimal import Decimal
import pytest
from models.ventas import (
    Ventas,
    _generar_lista_cuotas,
    _parsear_fecha_segura,
    _sumar_mes_seguro,
)
from models.db import ConexionBD
from models.bitacora import Bitacora
from utils.validaciones_ventas import validar_registro_venta, validar_actualizacion_venta


# ==============================================================================
# PRUEBAS UNITARIAS: INICIALIZACIÓN, GETTERS Y HELPERS (MODELO VENTAS)
# ==============================================================================

def test_unit_ventas_inicializacion_y_getters():
    """Unitaria: Verifica que el constructor mapee y convierta correctamente los tipos de datos."""
    data = {
        'cedula_cliente': 'V-12345678',
        'placa': 'ABC123A',
        'tipo_venta': 'Contado',
        'poder': True,
        'traspaso_papel': False,
        'monto_recibido': '1500.50',
        'precio_vehiculo': '3000',
        'deuda_pendiente': '1499.50',
        'fecha_vencimiento': '2026-12-31',
        'tasa_interes': '12.5',
        'frecuencia_pago': 'Quincenal',
        'cantidad_cuotas': '6',
        'fecha_inicio_cuotas': '2026-12-15',
        'cod_metodo': 1,
        'cod_moneda': 1,
        'cod_banco': 2,
        'cod_mon_digital': 3,
        'referencia': 'REF12345'
    }

    venta = Ventas(data)

    assert venta.cedula_cliente == 'V-12345678'
    assert venta.placa == 'ABC123A'
    assert venta.tipo_venta == 'contado'
    assert venta.poder == 1
    assert venta.traspaso_papel == 0
    assert venta.monto_recibido == 1500.50
    assert venta.precio_total == 3000.0
    assert venta.deuda_pendiente == 1499.50
    assert venta.fecha_vencimiento == '2026-12-31'
    assert venta.tasa_interes == 12.5
    # En ventas de contado fuerza frecuencia 'Contado' y cantidad_cuotas = 1
    assert venta.frecuencia_pago == 'Contado'
    assert venta.cantidad_cuotas == 1
    assert venta.fecha_inicio_cuotas == '2026-12-15'
    assert venta.cuotas == []
    assert venta.cod_metodo == 1
    assert venta.cod_moneda == 1
    assert venta.cod_banco == 2
    assert venta.cod_mon_digital == 3
    assert venta.referencia == 'REF12345'


def test_unit_ventas_inicializacion_credito_y_cuotas_json():
    """Unitaria: Verifica inicialización a crédito con frecuencia, cuotas en JSON y respaldo 'refencia'."""
    data = {
        'tipo_venta': 'credito',
        'tasa_interes': '10',
        'frecuencia_pago': 'quincenal',
        'cantidad_cuotas': '2',
        'cuotas': '[{"numero_cuota": 1, "monto_cuota": 500, "fecha_vencimiento": "2027-01-15"}]',
        'refencia': 'REF-ALT-99'
    }

    venta = Ventas(data)

    assert venta.tipo_venta == 'credito'
    assert venta.tasa_interes == 10.0
    assert venta.frecuencia_pago == 'Quincenal'
    assert venta.cantidad_cuotas == 2
    assert len(venta.cuotas) == 1
    assert venta.cuotas[0]['monto_cuota'] == 500
    assert venta.referencia == 'REF-ALT-99'


def test_unit_ventas_inicializacion_valores_por_defecto_y_typo_refencia():
    """Unitaria: Verifica valores por defecto y respaldo para la clave alternativa 'refencia'."""
    venta = Ventas({'refencia': 'REF-ALT-99'})

    assert venta.cedula_cliente is None
    assert venta.placa is None
    assert venta.tipo_venta == ''
    assert venta.poder == 0
    assert venta.traspaso_papel == 0
    assert venta.monto_recibido == 0.0
    assert venta.precio_total == 0.0
    assert venta.deuda_pendiente == 0.0
    assert venta.tasa_interes == 0.0
    assert venta.frecuencia_pago == 'Contado'
    assert venta.cantidad_cuotas == 1
    assert venta.cuotas == []
    assert venta.referencia == 'REF-ALT-99'


def test_unit_ventas_inicializacion_cuotas_json_malformado_y_tipo_no_lista():
    """Unitaria: Si 'cuotas' trae JSON inválido o tipo no lista, inicializa como lista vacía."""
    venta_json_malo = Ventas({'tipo_venta': 'credito', 'cuotas': '{json_malformado'})
    venta_tipo_raro = Ventas({'tipo_venta': 'credito', 'cuotas': 12345})

    assert venta_json_malo.cuotas == []
    assert venta_tipo_raro.cuotas == []


def test_unit_generar_lista_cuotas_ajuste_ultimo_centavo():
    """Unitaria: Verifica generación de cuotas mensuales y ajuste de redondeo en la última cuota."""
    cuotas = _generar_lista_cuotas(100.0, 3, 'Mensual', '2027-01-31')

    assert len(cuotas) == 3
    assert cuotas[0] == {'numero_cuota': 1, 'monto_cuota': 33.33, 'fecha_vencimiento': '2027-01-31'}
    assert cuotas[1] == {'numero_cuota': 2, 'monto_cuota': 33.33, 'fecha_vencimiento': '2027-02-28'}
    assert cuotas[2] == {'numero_cuota': 3, 'monto_cuota': 33.34, 'fecha_vencimiento': '2027-03-31'}
    assert round(sum(c['monto_cuota'] for c in cuotas), 2) == 100.0


def test_unit_helpers_parsear_fecha_sumar_mes_y_frecuencias_cuotas():
    """Unitaria: Cubre todas las ramas de _parsear_fecha_segura, _sumar_mes_seguro y _generar_lista_cuotas."""
    assert _parsear_fecha_segura(None) is None
    assert _parsear_fecha_segura("") is None
    assert _parsear_fecha_segura(datetime(2026, 12, 15, 14, 30)) == date(2026, 12, 15)
    assert _parsear_fecha_segura(date(2026, 12, 15)) == date(2026, 12, 15)
    assert _parsear_fecha_segura("2027-01-10") == date(2027, 1, 10)
    assert _parsear_fecha_segura("fecha-invalida") is None

    # Cambio de año en _sumar_mes_seguro
    assert _sumar_mes_seguro(date(2026, 12, 31), 1) == date(2027, 1, 31)

    # Saldo <= 0 retorna lista vacía
    assert _generar_lista_cuotas(0, 3, 'Mensual', '2027-01-01') == []

    # Frecuencias Semanal y Quincenal con fecha explícita
    sem = _generar_lista_cuotas(200.0, 2, 'Semanal', '2027-01-01')
    assert [c['fecha_vencimiento'] for c in sem] == ['2027-01-01', '2027-01-08']

    quin = _generar_lista_cuotas(200.0, 2, 'Quincenal', '2027-01-01')
    assert [c['fecha_vencimiento'] for c in quin] == ['2027-01-01', '2027-01-16']

    # fecha_inicio=None para semanal, quincenal y mensual
    hoy = date.today()
    sem_auto = _generar_lista_cuotas(100.0, 1, 'semanal', None)
    assert sem_auto[0]['fecha_vencimiento'] == (hoy + timedelta(days=7)).strftime('%Y-%m-%d')

    quin_auto = _generar_lista_cuotas(100.0, 1, 'quincenal', None)
    assert quin_auto[0]['fecha_vencimiento'] == (hoy + timedelta(days=15)).strftime('%Y-%m-%d')

    mes_auto = _generar_lista_cuotas(100.0, 1, 'mensual', None)
    assert mes_auto[0]['fecha_vencimiento'] == _sumar_mes_seguro(hoy, 1).strftime('%Y-%m-%d')


# ==============================================================================
# PRUEBAS UNITARIAS: CONSULTAS DE CATÁLOGOS Y BÚSQUEDAS (MODELO VENTAS)
# ==============================================================================

def test_unit_ventas_obtener_tasa_actual_exitoso(mocker):
    """Unitaria: Verifica la obtención de la última tasa de cambio como float."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {"valor": Decimal("45.75")}
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_tasa_actual()

    assert resultado == 45.75
    assert isinstance(resultado, float)
    mock_cursor.execute.assert_called_once_with(
        "SELECT valor FROM tasa_cambio ORDER BY fecha DESC, id DESC LIMIT 1"
    )
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_tasa_actual_sin_registros(mocker):
    """Unitaria: Verifica retorno 0.0 si no hay tasa registrada."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_tasa_actual()

    assert resultado == 0.0
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_tasa_actual_error_bd(mocker):
    """Unitaria: Verifica retorno 0.0 y cierre de recursos si falla la consulta SQL de tasa."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Error SQL tasa")
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_tasa_actual()

    assert resultado == 0.0
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_bancos(mocker):
    """Unitaria: Verifica la obtención del catálogo de bancos activos y cierre de recursos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    bancos_ficticios = [{"cod_banco": 1, "nombre_banco": "Banesco"}]

    mock_cursor.fetchall.return_value = bancos_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_bancos()

    assert resultado == bancos_ficticios
    mock_cursor.execute.assert_called_once_with("SELECT * FROM banco WHERE estado = 'Activo'")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_metodos_pago(mocker):
    """Unitaria: Verifica la obtención del catálogo de métodos de pago activos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    metodos_ficticios = [{"cod_metodo": 2, "nombre": "Efectivo"}]

    mock_cursor.fetchall.return_value = metodos_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_metodos_pago()

    assert resultado == metodos_ficticios
    mock_cursor.execute.assert_called_once_with("SELECT * FROM metodo_pago WHERE estado = 'Activo'")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_monedas(mocker):
    """Unitaria: Verifica la obtención del catálogo de monedas activas."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    monedas_ficticias = [{"cod_moneda": 1, "nombre": "USD"}]

    mock_cursor.fetchall.return_value = monedas_ficticias
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_monedas()

    assert resultado == monedas_ficticias
    mock_cursor.execute.assert_called_once_with("SELECT * FROM moneda WHERE estado = 'Activo'")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_moneda_digital(mocker):
    """Unitaria: Verifica la obtención del catálogo de monedas digitales activas."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    digitales_ficticias = [{"cod_mon_digital": 1, "nombre": "Zelle"}]

    mock_cursor.fetchall.return_value = digitales_ficticias
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_moneda_digital()

    assert resultado == digitales_ficticias
    mock_cursor.execute.assert_called_once_with("SELECT * FROM moneda_digital WHERE estado = 1")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_clientes(mocker):
    """Unitaria: Verifica la obtención de clientes activos desde la base de seguridad."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    clientes_ficticios = [{"cedula_usuario": "V-1111", "nombre": "Ana"}]

    mock_cursor.fetchall.return_value = clientes_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Ventas.obtener_clientes()

    assert resultado == clientes_ficticios
    mock_cursor.execute.assert_called_once_with(
        "SELECT cedula_usuario, nombre, apellido FROM t_usuario WHERE estado = 1"
    )
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_buscar_por_placa_encontrado_y_normalizado(mocker):
    """Unitaria: Verifica normalización de placa y conversión de precio Decimal a float."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    vehiculo_ficticio = {
        "placa": "XYZ987", "marca": "Toyota", "modelo": "Corolla",
        "anio": 2022, "color": "Rojo", "tipo": "Sedán", "precio": Decimal("18500.50"),
        "estado": "Disponible", "foto": "url_foto"
    }

    mock_cursor.fetchone.return_value = vehiculo_ficticio
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.buscar_por_placa("  xyz987  ")

    assert resultado["exito"] is True
    assert resultado["vehiculo"]["placa"] == "XYZ987"
    assert resultado["vehiculo"]["precio"] == 18500.5
    assert isinstance(resultado["vehiculo"]["precio"], float)
    _, params_sql = mock_cursor.execute.call_args[0]
    assert params_sql == ("XYZ987",)
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_buscar_por_placa_no_encontrado(mocker):
    """Unitaria: Verifica que retorne None si el vehículo no existe o no está disponible."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.buscar_por_placa("NOEXISTE")

    assert resultado is None
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_buscar_cliente_por_termino(mocker):
    """Unitaria: Verifica la búsqueda de un cliente por término en base de seguridad."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    cliente_ficticio = {"cedula_usuario": "V-12345", "nombre": "Luis", "apellido": "Sivira"}

    mock_cursor.fetchone.return_value = cliente_ficticio
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Ventas.buscar_cliente("Luis")

    assert resultado == cliente_ficticio
    _, params_sql = mock_cursor.execute.call_args[0]
    assert params_sql == ("%Luis%", "%Luis%", "%Luis%", "%Luis%")
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_buscar_cliente_no_encontrado(mocker):
    """Unitaria: Verifica que retorne None cuando no hay coincidencia de cliente."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion)

    resultado = Ventas.buscar_cliente("Inexistente")

    assert resultado is None
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: TRANSACCIÓN DE REGISTRO DE VENTA (CAMINOS DE ÉXITO Y ERROR)
# ==============================================================================

def test_unit_ventas_registrar_exitoso_efectivo(mocker):
    """Unitaria: Verifica el flujo transaccional completo con pago en efectivo (método 2)."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[10, 20, 30, 40])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    data = {
        'cedula_cliente': 'V-12345678',
        'placa': 'ABC123A',
        'tipo_venta': 'Contado',
        'monto_recibido': 500,
        'precio_vehiculo': 500,
        'deuda_pendiente': 0,
        'fecha_vencimiento': '2026-12-31',
        'cod_metodo': '2',  # Efectivo
        'cod_moneda': 1
    }

    venta = Ventas(data)
    resultado = venta.registrar("V-Admin")

    assert resultado == {"status": True, "cod_venta": 10}
    sqls = [call.args[0] for call in mock_cursor.execute.call_args_list]
    assert not any("det_banco" in s or "det_nom_digital" in s or "INSERT INTO cuotas" in s for s in sqls)
    cxc_call = [c for c in mock_cursor.execute.call_args_list if "cuentas_por_cobrar" in c.args[0]][0]
    assert cxc_call.args[1] == (500.0, 500.0, 0.0, 'Contado', 1, 0.0, None, None, 'pagado', 10)
    mock_cursor.execute.assert_any_call("UPDATE vehiculo SET estado = 'Vendido' WHERE placa = %s", ('ABC123A',))
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=1, cod_modulo=14)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_registrar_exitoso_metodo_bancario_credito(mocker):
    """Unitaria: Verifica inserción en cuentas_por_cobrar (con interés), cuotas y det_banco."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[11, 21, 31, 41])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    data = {
        'cedula_cliente': 'V-22222222',
        'placa': 'DEF456',
        'tipo_venta': 'credito',
        'monto_recibido': 1000,
        'precio_vehiculo': 5000,
        'deuda_pendiente': 4400,
        'tasa_interes': 10,
        'frecuencia_pago': 'Quincenal',
        'cantidad_cuotas': 2,
        'fecha_inicio_cuotas': '2027-01-15',
        'fecha_vencimiento': '2027-01-30',
        'cod_metodo': '3',  # Bancario
        'cod_moneda': 2,
        'cod_banco': 5,
        'referencia': 'TRF-9988'
    }

    venta = Ventas(data)
    resultado = venta.registrar("V-Admin")

    assert resultado == {"status": True, "cod_venta": 11}
    cxc_call = [c for c in mock_cursor.execute.call_args_list if "cuentas_por_cobrar" in c.args[0]][0]
    assert cxc_call.args[1] == (
        5400.0, 1000.0, 10.0, 'Quincenal', 2, 4400.0,
        '2027-01-15', '2027-01-30 23:59:59', 'pendiente', 11
    )
    cuotas_calls = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO cuotas" in c.args[0]]
    assert len(cuotas_calls) == 2
    assert cuotas_calls[0].args[1] == (21, 1, 2200.0, '2027-01-15')
    assert cuotas_calls[1].args[1] == (21, 2, 2200.0, '2027-01-30')

    banco_call = [c for c in mock_cursor.execute.call_args_list if "det_banco" in c.args[0]][0]
    assert banco_call.args[1] == (1000.0, 'TRF-9988', 5, 41)
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=1, cod_modulo=14)
    mock_conexion.commit.assert_called_once()


def test_unit_ventas_registrar_exitoso_metodo_digital(mocker):
    """Unitaria: Verifica inserción en det_nom_digital y cod_moneda=None en det_pago."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[12, 22, 32, 42])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    data = {
        'cedula_cliente': 'V-33333333',
        'placa': 'GHI789',
        'tipo_venta': 'contado',
        'monto_recibido': 2500,
        'precio_vehiculo': 2500,
        'deuda_pendiente': 0,
        'fecha_vencimiento': '2026-12-31',
        'cod_metodo': '4',  # Digital
        'cod_moneda': 1,    # Debe ignorarse (guardarse None en det_pago)
        'cod_mon_digital': 2,
        'referencia': 'ZELLE-01'
    }

    venta = Ventas(data)
    resultado = venta.registrar("V-Admin")

    assert resultado == {"status": True, "cod_venta": 12}
    det_pago_call = [c for c in mock_cursor.execute.call_args_list if "det_pago" in c.args[0]][0]
    assert det_pago_call.args[1][4] is None  # cod_moneda en None
    digital_call = [c for c in mock_cursor.execute.call_args_list if "det_nom_digital" in c.args[0]][0]
    assert digital_call.args[1] == (2500.0, 'ZELLE-01', 2, 42)
    mock_conexion.commit.assert_called_once()


def test_unit_ventas_registrar_sin_pago_inicial_y_cuotas_personalizadas(mocker):
    """Unitaria: Verifica registro a crédito sin inicial (omite tablas de pago) y guarda cuotas personalizadas."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[15, 25])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    data = {
        'cedula_cliente': 'V-44444444',
        'placa': 'JKL000',
        'tipo_venta': 'credito',
        'monto_recibido': 0,
        'precio_vehiculo': 8000,
        'deuda_pendiente': 8000,
        'cantidad_cuotas': 2,
        'frecuencia_pago': 'Personalizado',
        'cuotas': [
            {'numero_cuota': 1, 'monto_cuota': 3000, 'fecha_vencimiento': '2027-03-01'},
            {'numero_cuota': 2, 'monto_cuota': 5000, 'fecha_vencimiento': '2027-06-01'},
        ]
    }

    venta = Ventas(data)
    resultado = venta.registrar("V-Admin")

    assert resultado == {"status": True, "cod_venta": 15}
    sqls = [call.args[0] for call in mock_cursor.execute.call_args_list]
    assert not any("pago_cuentas" in s or "det_pago" in s for s in sqls)
    cuotas_calls = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO cuotas" in c.args[0]]
    assert len(cuotas_calls) == 2
    assert cuotas_calls[0].args[1] == (25, 1, 3000.0, '2027-03-01')
    assert cuotas_calls[1].args[1] == (25, 2, 5000.0, '2027-06-01')
    mock_conexion.commit.assert_called_once()


def test_unit_ventas_registrar_credito_sin_cuotas_generadas_por_deuda_cero(mocker):
    """Unitaria: Cubre crédito cuando _generar_lista_cuotas retorna [] y fecha_vencimiento es None."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    type(mock_cursor).lastrowid = mocker.PropertyMock(side_effect=[18, 28, 38, 48])
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    venta = Ventas({
        'cedula_cliente': 'V-77777777',
        'placa': 'ZZZ999',
        'tipo_venta': 'credito',
        'monto_recibido': 1000,
        'precio_vehiculo': 1000,
        'fecha_vencimiento': None,
        'cod_metodo': '2',
        'cod_moneda': 1
    })

    resultado = venta.registrar("V-Admin")

    assert resultado == {"status": True, "cod_venta": 18}
    sqls = [call.args[0] for call in mock_cursor.execute.call_args_list]
    assert not any("INSERT INTO cuotas" in s for s in sqls)
    cxc_call = [c for c in mock_cursor.execute.call_args_list if "cuentas_por_cobrar" in c.args[0]][0]
    assert cxc_call.args[1][6] is None  # fecha_inicio_guardar
    assert cxc_call.args[1][7] is None  # fecha_venc_dt
    assert cxc_call.args[1][8] == 'pagado'


def test_unit_ventas_registrar_falla_validacion(mocker):
    """Unitaria: Verifica que no abra conexión/transacción si la validación previa falla."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": False, "error": "Faltan datos"})
    mock_obtener = mocker.patch.object(ConexionBD, "obtener_conexion")

    venta = Ventas({})
    resultado = venta.registrar("V-Admin")

    assert resultado == {"status": False, "error": "Faltan datos"}
    mock_obtener.assert_not_called()


def test_unit_ventas_registrar_metodo_pago_no_reconocido_hace_rollback(mocker):
    """Unitaria: Verifica rollback() y cierre de recursos ante método de pago inválido."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.lastrowid = 1
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    data = {
        'cedula_cliente': 'V-55555555',
        'placa': 'MNO111',
        'tipo_venta': 'contado',
        'monto_recibido': 100,
        'precio_vehiculo': 100,
        'deuda_pendiente': 0,
        'cod_metodo': '99',  # Inexistente
    }

    venta = Ventas(data)
    resultado = venta.registrar("V-Admin")

    assert resultado["status"] is False
    assert "Método de pago no reconocido: 99" in resultado["error"]
    mock_conexion.rollback.assert_called_once()
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_registrar_error_sql_hace_rollback(mocker):
    """Unitaria: Verifica rollback() y cierre seguro cuando falla una consulta SQL."""
    mocker.patch("utils.validaciones_ventas.validar_registro_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Error de integridad BD")
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    venta = Ventas({'placa': 'ABC123', 'monto_recibido': 100, 'cod_metodo': '2'})
    resultado = venta.registrar("V-Admin")

    assert resultado == {"status": False, "error": "Error de integridad BD"}
    mock_conexion.rollback.assert_called_once()
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: VALIDACIONES DE VENTAS Y PLAN DE CUOTAS
# ==============================================================================

def test_unit_validacion_registro_credito_valido_con_interes_y_cuotas():
    """Unitaria: Valida cálculo de interés y suma de cuotas personalizadas."""
    hoy = date.today()
    f1 = (hoy + timedelta(days=15)).strftime('%Y-%m-%d')
    f2 = (hoy + timedelta(days=30)).strftime('%Y-%m-%d')
    venta = Ventas({
        'cedula_cliente': 'V-12345678',
        'placa': 'ABC123',
        'tipo_venta': 'credito',
        'precio_vehiculo': 10000,
        'monto_recibido': 2000,
        'tasa_interes': 10,  # 8000 * 10% = 800 -> deuda 8800
        'deuda_pendiente': 8800,
        'frecuencia_pago': 'Quincenal',
        'cantidad_cuotas': 2,
        'fecha_inicio_cuotas': f1,
        'fecha_vencimiento': f2,
        'cuotas': [
            {'numero_cuota': 1, 'monto_cuota': 4400, 'fecha_vencimiento': f1},
            {'numero_cuota': 2, 'monto_cuota': 4400, 'fecha_vencimiento': f2},
        ],
        'cod_metodo': '2',
        'cod_moneda': '1'
    })

    assert validar_registro_venta(venta) == {"status": True}


def test_unit_validacion_registro_credito_rechaza_cuotas_con_suma_incorrecta():
    """Unitaria: Rechaza cronograma cuyas cuotas no coincidan con el saldo a financiar."""
    hoy = date.today()
    f1 = (hoy + timedelta(days=15)).strftime('%Y-%m-%d')
    f2 = (hoy + timedelta(days=30)).strftime('%Y-%m-%d')
    venta = Ventas({
        'cedula_cliente': 'V-12345678',
        'placa': 'ABC123',
        'tipo_venta': 'credito',
        'precio_vehiculo': 10000,
        'monto_recibido': 2000,
        'tasa_interes': 0,
        'deuda_pendiente': 8000,
        'frecuencia_pago': 'Quincenal',
        'cantidad_cuotas': 2,
        'fecha_inicio_cuotas': f1,
        'fecha_vencimiento': f2,
        'cuotas': [
            {'numero_cuota': 1, 'monto_cuota': 3000, 'fecha_vencimiento': f1},
            {'numero_cuota': 2, 'monto_cuota': 4000, 'fecha_vencimiento': f2},
        ],
        'cod_metodo': '2',
        'cod_moneda': '1'
    })

    res = validar_registro_venta(venta)
    assert res["status"] is False
    assert "suma de las cuotas" in res["error"]


def test_unit_validacion_actualizacion_venta_valida_cuotas_y_frecuencia():
    """Unitaria: Valida campos nuevos en actualización de venta a crédito."""
    futuro = (date.today() + timedelta(days=30)).strftime('%Y-%m-%d')
    res_ok = validar_actualizacion_venta({
        'cod_venta': 1,
        'cedula_cliente': 'V-123456',
        'tipo_venta': 'credito',
        'deuda_total': 5000,
        'cantidad_cuotas': 5,
        'frecuencia_pago': 'Mensual',
        'fecha_inicio_cuotas': futuro,
        'fecha_vencimiento': futuro
    })
    assert res_ok == {"status": True}

    res_bad = validar_actualizacion_venta({
        'cod_venta': 1,
        'cedula_cliente': 'V-123456',
        'tipo_venta': 'credito',
        'deuda_total': 5000,
        'frecuencia_pago': 'Anual',
        'fecha_vencimiento': futuro
    })
    assert res_bad["status"] is False


# ==============================================================================
# PRUEBAS UNITARIAS: OBTENER DATOS DE FACTURA / COMPROBANTE
# ==============================================================================

def test_unit_ventas_obtener_datos_factura_exitoso(mocker):
    """Unitaria: Verifica armado de factura con cuotas, conversión Decimal->float y cierre de ambas BD."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    venta_row = {
        'cod_venta': 7,
        'cod_cuentas': 14,
        'cedula_cliente': 'V-9999',
        'precio': Decimal('15000.00'),
        'deuda_total': Decimal('15000.00'),
        'saldo_pendiente': Decimal('5000.00')
    }
    total_row = {'total_pagado': Decimal('10000.00')}
    pagos_rows = [{'cod_pagos': 1, 'monto_abonado': Decimal('10000.00')}]
    cuotas_rows = [{'cod_cuota': 1, 'numero_cuota': 1, 'monto_cuota': Decimal('5000.00'), 'estado_actual': 'Pendiente'}]
    cliente_row = {'cedula_usuario': 'V-9999', 'nombre': 'Carlos', 'apellido': 'Pérez'}

    mock_cursor.fetchone.side_effect = [venta_row, total_row]
    mock_cursor.fetchall.side_effect = [pagos_rows, cuotas_rows]
    mock_cursor_seg.fetchone.return_value = cliente_row

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    resultado = Ventas.obtener_datos_factura(7)

    assert resultado is not None
    assert resultado['venta']['precio'] == 15000.0
    assert isinstance(resultado['venta']['precio'], float)
    assert resultado['venta']['total_pagado'] == 10000.0
    assert resultado['pagos'][0]['monto_abonado'] == 10000.0
    assert isinstance(resultado['pagos'][0]['monto_abonado'], float)
    assert resultado['cuotas'] == cuotas_rows
    assert resultado['cliente'] == cliente_row

    mock_cursor_seg.close.assert_called_once()
    mock_conexion_seg.close.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_datos_factura_venta_no_existe(mocker):
    """Unitaria: Verifica que retorne None y no abra BD de seguridad si la venta no existe."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_seg = mocker.patch.object(ConexionBD, "obtener_conexion_seguridad")

    resultado = Ventas.obtener_datos_factura(999)

    assert resultado is None
    mock_seg.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_datos_factura_cliente_no_disponible(mocker):
    """Unitaria: Verifica el diccionario de respaldo si el cliente no existe en seguridad."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    mock_cursor.fetchone.side_effect = [
        {'cod_venta': 8, 'cedula_cliente': 'V-0000', 'precio': None, 'deuda_total': None, 'saldo_pendiente': None},
        None
    ]
    mock_cursor.fetchall.return_value = []
    mock_cursor_seg.fetchone.return_value = None

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    resultado = Ventas.obtener_datos_factura(8)

    assert resultado['cliente']['nombre'] == 'Cliente'
    assert resultado['cliente']['apellido'] == 'no disponible'
    assert resultado['venta']['precio'] == 0.0
    assert resultado['venta']['total_pagado'] == 0.0
    assert resultado['cuotas'] == []


def test_unit_ventas_obtener_datos_factura_error_bd(mocker):
    """Unitaria: Verifica manejo de excepción retornando None y cerrando recursos abiertos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Fallo de consulta")
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.obtener_datos_factura(1)

    assert resultado is None
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_datos_factura_error_al_abrir_conexion_y_en_seguridad(mocker):
    """Unitaria: Cubre ramas finally con recursos nulos y fallo en la consulta de seguridad."""
    # 1. Falla obtener_conexion antes de asignar conexion/cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", side_effect=Exception("Sin conexión"))
    assert Ventas.obtener_datos_factura(1) is None

    # 2. Falla cursor_cliente.execute después de abrir ambas conexiones
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    mock_cursor.fetchone.side_effect = [
        {'cod_venta': 9, 'cod_cuentas': None, 'cedula_cliente': 'V-1111', 'precio': 100, 'deuda_total': 100, 'saldo_pendiente': 0},
        {'total_pagado': 100},
    ]
    mock_cursor.fetchall.return_value = []
    mock_cursor_seg.execute.side_effect = Exception("Error en seguridad")

    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)

    assert Ventas.obtener_datos_factura(9) is None
    mock_cursor_seg.close.assert_called_once()
    mock_conexion_seg.close.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: LISTADO GENERAL (OBTENER TODAS)
# ==============================================================================

def test_unit_ventas_obtener_todas_exitoso(mocker):
    """Unitaria: Verifica listado de ventas con cuotas, conteos, nombre de cliente y bitácora."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_conexion_seg = mocker.MagicMock()
    mock_cursor_seg = mocker.MagicMock()

    ventas_ficticias = [{"cod_venta": 1, "cod_cuentas": 50, "placa": "ABC123", "cedula_usuario": "V-1111"}]
    cuotas_ficticias = [
        {"cod_cuota": 1, "cod_cuentas": 50, "numero_cuota": 1, "estado": "Pagada", "estado_actual": "Pagada"},
        {"cod_cuota": 2, "cod_cuentas": 50, "numero_cuota": 2, "estado": "Pendiente", "estado_actual": "Vencida"},
    ]
    clientes_ficticios = [{"cedula_usuario": "V-1111", "nombre": "Ana", "apellido": "Pérez"}]

    mock_cursor.fetchall.side_effect = [ventas_ficticias, cuotas_ficticias]
    mock_cursor_seg.fetchall.return_value = clientes_ficticios
    mock_conexion.cursor.return_value = mock_cursor
    mock_conexion_seg.cursor.return_value = mock_cursor_seg

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", return_value=mock_conexion_seg)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.obtener_todas("V-Admin")

    assert len(resultado) == 1
    assert resultado[0]['cuotas'] == cuotas_ficticias
    assert resultado[0]['cuotas_pagadas'] == 1
    assert resultado[0]['cuotas_vencidas'] == 1
    assert resultado[0]['nombre_cliente'] == "Ana Pérez"
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=2, cod_modulo=14)
    mock_cursor_seg.close.assert_called_once()
    mock_conexion_seg.close.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_todas_sin_cuentas_y_error_seguridad(mocker):
    """Unitaria: Cubre ventas sin cod_cuentas y excepción no bloqueante al consultar seguridad."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchall.return_value = [
        {"cod_venta": 2, "cod_cuentas": None, "cedula_usuario": "V-2222"}
    ]
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(ConexionBD, "obtener_conexion_seguridad", side_effect=Exception("Seguridad caída"))
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.obtener_todas("V-Admin")

    assert len(resultado) == 1
    assert resultado[0]['cuotas'] == []
    assert resultado[0]['cuotas_pagadas'] == 0
    assert resultado[0]['cuotas_vencidas'] == 0
    assert resultado[0]['nombre_cliente'] == ""
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=2, cod_modulo=14)
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_obtener_todas_error_bd_retorna_lista_vacia(mocker):
    """Unitaria: Verifica que ante error SQL retorne lista vacía sin registrar bitácora."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Timeout SQL")
    mock_conexion.cursor.return_value = mock_cursor

    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.obtener_todas("V-Admin")

    assert resultado == []
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


# ==============================================================================
# PRUEBAS UNITARIAS: ELIMINACIÓN (ANULACIÓN) Y ACTUALIZACIÓN DE VENTA
# ==============================================================================

def test_unit_ventas_eliminar_anulacion_exitosa(mocker):
    """Unitaria: Verifica anulación de venta, liberación de vehículo/catálogo y anulación de cxc/pagos."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {'placa': 'ABC123A'}
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.eliminar(5, "V-Admin")

    assert resultado is True
    mock_cursor.execute.assert_any_call("UPDATE vehiculo SET estado = 'Disponible' WHERE placa = %s", ('ABC123A',))
    mock_cursor.execute.assert_any_call("UPDATE catalogo SET estado = 'Activo' WHERE placa = %s", ('ABC123A',))
    mock_cursor.execute.assert_any_call("UPDATE ventas SET estado = 'Anulada' WHERE cod_venta = %s", (5,))
    mock_cursor.execute.assert_any_call("UPDATE cuentas_por_cobrar SET estado = 'anulada', deuda = 0 WHERE cod_venta = %s", (5,))
    sqls = [c.args[0] for c in mock_cursor.execute.call_args_list]
    assert any("UPDATE pago_cuentas" in s for s in sqls)
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=4, cod_modulo=14)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_eliminar_sin_detalle_placa(mocker):
    """Unitaria: Si no encuentra detalle de placa, omite liberar vehículo pero anula venta."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.eliminar(99, "V-Admin")

    assert resultado is True
    sqls = [c.args[0] for c in mock_cursor.execute.call_args_list]
    assert not any("UPDATE vehiculo" in s for s in sqls)
    mock_conexion.commit.assert_called_once()


def test_unit_ventas_eliminar_error_hace_rollback_y_retorna_false(mocker):
    """Unitaria: Verifica rollback() y retorno False cuando falla la anulación."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Error SQL al anular")
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.eliminar(5, "V-Admin")

    assert resultado is False
    mock_conexion.rollback.assert_called_once()
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_actualizar_venta_no_existe(mocker):
    """Unitaria: Verifica error cuando el código de venta no existe."""
    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.actualizar({'cod_venta': 999}, "V-Admin")

    assert resultado == {"status": False, "error": "La venta indicada no existe."}
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_actualizar_falla_validacion(mocker):
    """Unitaria: Verifica retorno de error si la validación falla tras consultar la venta."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": False, "error": "Monto inválido"})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {
        'tipo_venta': 'credito',
        'cod_cuentas': 10,
        'deuda_total': 1000.0,
        'frecuencia_pago': 'Mensual',
        'cantidad_cuotas': 2,
        'fecha_inicio_cuotas': '2026-11-01'
    }
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.actualizar({'cod_venta': 3}, "V-Admin")

    assert resultado == {"status": False, "error": "Monto inválido"}
    mock_conexion.commit.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_actualizar_rechaza_venta_contado(mocker):
    """Unitaria: Solo se pueden editar ventas a crédito."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.return_value = {
        'tipo_venta': 'contado',
        'cod_cuentas': 10,
        'deuda_total': 1000.0,
        'frecuencia_pago': 'Contado',
        'cantidad_cuotas': 1,
        'fecha_inicio_cuotas': None
    }
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.actualizar({'cod_venta': 3}, "V-Admin")

    assert resultado == {"status": False, "error": "Solo se pueden editar ventas a crédito."}
    mock_conexion.commit.assert_not_called()


def test_unit_ventas_actualizar_exitoso_saldo_pendiente_regenera_cuotas(mocker):
    """Unitaria: Verifica recálculo de deuda pendiente, regeneración de cuotas y estado 'pendiente'."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {
            'tipo_venta': 'credito',
            'cod_cuentas': 10,
            'deuda_total': 1200.0,
            'frecuencia_pago': 'Mensual',
            'cantidad_cuotas': 2,
            'fecha_inicio_cuotas': '2026-11-01'
        },
        {'total_pagado': 100.0},
        {'con_pagos': 0}
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    data = {
        'cod_venta': 3,
        'deuda_total': 1000.0,
        'fecha_vencimiento': '2026-11-30'
    }

    resultado = Ventas.actualizar(data, "V-Admin")

    assert resultado == {"status": True}
    mock_cursor.execute.assert_any_call("DELETE FROM cuotas WHERE cod_cuentas = %s", (10,))
    cuotas_calls = [c for c in mock_cursor.execute.call_args_list if "INSERT INTO cuotas" in c.args[0]]
    assert len(cuotas_calls) == 2

    update_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE cuentas_por_cobrar" in c.args[0]][0]
    assert update_call.args[1] == (
        1000.0, 900.0, 'Mensual', 2, '2026-11-01', '2026-11-30 23:59:59', 'pendiente', 3
    )
    mock_bitacora.assert_called_once_with("V-Admin", cod_accion=3, cod_modulo=14)
    mock_conexion.commit.assert_called_once()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()


def test_unit_ventas_actualizar_regenera_cuotas_autocompletando_fechas(mocker):
    """Unitaria: Autocompleta fecha_inicio_cuotas y fecha_vencimiento desde lista_cuotas cuando faltan."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {
            'tipo_venta': 'credito',
            'cod_cuentas': 10,
            'deuda_total': 1200.0,
            'frecuencia_pago': 'Mensual',
            'cantidad_cuotas': 2,
            'fecha_inicio_cuotas': None
        },
        None,
        {'con_pagos': 0}
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.actualizar({'cod_venta': 3, 'deuda_total': 1000.0}, "V-Admin")

    assert resultado == {"status": True}
    update_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE cuentas_por_cobrar" in c.args[0]][0]
    assert update_call.args[1][4] is not None  # fecha_inicio_cuotas autocompletada
    assert str(update_call.args[1][5]).endswith("23:59:59")  # fecha_vencimiento autocompletada
    mock_conexion.commit.assert_called_once()


def test_unit_ventas_actualizar_con_cuotas_abonadas_no_borra_cuotas_y_marca_pagado(mocker):
    """Unitaria: Si ya hay cuotas con pagos o saldo queda en 0, conserva cuotas y marca 'pagado'."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {
            'tipo_venta': 'credito',
            'cod_cuentas': 12,
            'deuda_total': 1000.0,
            'frecuencia_pago': 'Mensual',
            'cantidad_cuotas': 2,
            'fecha_inicio_cuotas': '2026-11-01'
        },
        {'total_pagado': Decimal('700.00')},
        {'con_pagos': 1}
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    data = {
        'cod_venta': 4,
        'deuda_total': 700.0,
        'fecha_vencimiento': '2026-12-01'
    }

    resultado = Ventas.actualizar(data, "V-Admin")

    assert resultado == {"status": True}
    sqls = [c.args[0] for c in mock_cursor.execute.call_args_list]
    assert not any("DELETE FROM cuotas" in s for s in sqls)
    update_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE cuentas_por_cobrar" in c.args[0]][0]
    assert update_call.args[1] == (700.0, 0.0, '2026-12-01 23:59:59', 'pagado', 4)
    mock_conexion.commit.assert_called_once()


def test_unit_ventas_actualizar_sin_registro_pagos_y_sin_fecha_vencimiento(mocker):
    """Unitaria: Cubre rama else con cuotas_con_pagos > 0 y fecha_vencimiento en None."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {
            'tipo_venta': 'credito',
            'cod_cuentas': 12,
            'deuda_total': 1000.0,
            'frecuencia_pago': 'Mensual',
            'cantidad_cuotas': 2,
            'fecha_inicio_cuotas': '2026-11-01'
        },
        None,
        {'con_pagos': 1}
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mocker.patch.object(Bitacora, "registrar")

    resultado = Ventas.actualizar({'cod_venta': 4, 'deuda_total': 900.0}, "V-Admin")

    assert resultado == {"status": True}
    update_call = [c for c in mock_cursor.execute.call_args_list if "UPDATE cuentas_por_cobrar" in c.args[0]][0]
    assert update_call.args[1] == (900.0, 900.0, None, 'pendiente', 4)
    mock_conexion.commit.assert_called_once()


def test_unit_ventas_actualizar_rechaza_deuda_menor_a_pagado(mocker):
    """Unitaria: Rechaza actualización si nueva deuda_total es menor al monto ya abonado."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.fetchone.side_effect = [
        {
            'tipo_venta': 'credito',
            'cod_cuentas': 12,
            'deuda_total': 1000.0,
            'frecuencia_pago': 'Mensual',
            'cantidad_cuotas': 2,
            'fecha_inicio_cuotas': '2026-11-01'
        },
        {'total_pagado': Decimal('700.00')}
    ]
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)

    resultado = Ventas.actualizar({'cod_venta': 4, 'deuda_total': 500.0}, "V-Admin")

    assert resultado["status"] is False
    assert "$700.00" in resultado["error"]
    mock_conexion.commit.assert_not_called()


def test_unit_ventas_actualizar_error_sql_hace_rollback(mocker):
    """Unitaria: Verifica rollback() y cierre de recursos si falla la actualización."""
    mocker.patch("utils.validaciones_ventas.validar_actualizacion_venta", return_value={"status": True})

    mock_conexion = mocker.MagicMock()
    mock_cursor = mocker.MagicMock()
    mock_cursor.execute.side_effect = Exception("Error al actualizar cxc")
    mock_conexion.cursor.return_value = mock_cursor
    mocker.patch.object(ConexionBD, "obtener_conexion", return_value=mock_conexion)
    mock_bitacora = mocker.patch.object(Bitacora, "registrar")

    data = {'cod_venta': 3, 'deuda_total': 1000.0, 'fecha_vencimiento': '2026-11-30'}
    resultado = Ventas.actualizar(data, "V-Admin")

    assert resultado == {"status": False, "error": "Error al actualizar cxc"}
    mock_conexion.rollback.assert_called_once()
    mock_conexion.commit.assert_not_called()
    mock_bitacora.assert_not_called()
    mock_cursor.close.assert_called_once()
    mock_conexion.close.assert_called_once()