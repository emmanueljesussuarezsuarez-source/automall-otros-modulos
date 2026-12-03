import os


def _db_negocio_default() -> str:
    if os.getenv("FLASK_ENV") == "testing":
        return os.getenv("DB_TEST_NEGOCIO_NAME", "automall_test")
    return os.getenv("DB_NEGOCIO_NAME", "automall")


def _db_seguridad_default() -> str:
    if os.getenv("FLASK_ENV") == "testing":
        return os.getenv("DB_TEST_SEGURIDAD_NAME", "seguridad_test")
    return os.getenv("DB_SEGURIDAD_NAME", "seguridad")


class Config:
    # Base de datos principal (Vehículos, Ventas, Clientes)
    DB_NEGOCIO = {
        'host': os.getenv('DB_HOST', 'localhost'),
        'user': os.getenv('DB_USER', 'root'),
        'password': os.getenv('DB_PASSWORD', ''),  # nosec B105
        'database': _db_negocio_default()
    }

    # Base de datos de seguridad (Usuarios, Permisos, Bitácora)
    DB_SEGURIDAD = {
        'host': os.getenv('DB_HOST', 'localhost'),
        'user': os.getenv('DB_USER', 'root'),
        'password': os.getenv('DB_PASSWORD', ''),  # nosec B105
        'database': _db_seguridad_default()
    }
