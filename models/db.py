import threading
import mysql.connector
from mysql.connector import pooling
from config import Config


class ConexionBD:
    _lock = threading.Lock()
    _pool_negocio = None
    _pool_seguridad = None

    @classmethod
    def _get_pool_negocio(cls):
        if cls._pool_negocio is None:
            with cls._lock:
                if cls._pool_negocio is None:
                    cls._pool_negocio = pooling.MySQLConnectionPool(
                        pool_name="pool_automall_negocio",
                        pool_size=32,
                        pool_reset_session=True,
                        **Config.DB_NEGOCIO,
                    )
        return cls._pool_negocio

    @classmethod
    def _get_pool_seguridad(cls):
        if cls._pool_seguridad is None:
            with cls._lock:
                if cls._pool_seguridad is None:
                    cls._pool_seguridad = pooling.MySQLConnectionPool(
                        pool_name="pool_automall_seguridad",
                        pool_size=32,
                        pool_reset_session=True,
                        **Config.DB_SEGURIDAD,
                    )
        return cls._pool_seguridad

    @classmethod
    def obtener_conexion(cls):
        try:
            return cls._get_pool_negocio().get_connection()
        except pooling.PoolError:
            return mysql.connector.connect(**Config.DB_NEGOCIO)

    @classmethod
    def obtener_conexion_seguridad(cls):
        try:
            return cls._get_pool_seguridad().get_connection()
        except pooling.PoolError:
            return mysql.connector.connect(**Config.DB_SEGURIDAD)
