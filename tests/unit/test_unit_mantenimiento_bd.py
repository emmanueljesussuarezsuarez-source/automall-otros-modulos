# tests/unit/test_unit_mantenimiento_bd.py
import io
import os
import subprocess
import tempfile
import pytest
from unittest.mock import MagicMock, mock_open
from flask import Flask, Blueprint
from controllers.mantenimientobd_controller import mantenimiento_bp
from models.mantenimiento import Mantenimiento


@pytest.fixture
def client_mantenimiento():
    """Cliente Flask aislado para probar el módulo de Mantenimiento de BD."""
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.config["SECRET_KEY"] = "clave_test_mantenimiento"

    auth_bp = Blueprint("auth", __name__)

    @auth_bp.route("/login")
    def login():
        return "Login", 200

    @app.route("/")
    def index():
        return "Inicio", 200

    app.register_blueprint(auth_bp)
    app.register_blueprint(mantenimiento_bp)

    with app.test_client() as client:
        yield client


def _set_sesion(client, cod_rol=1, cedula="14094670", nombre="Admin"):
    with client.session_transaction() as sess:
        sess["cedula_usuario"] = cedula
        sess["usuario_nombre"] = nombre
        sess["cod_rol"] = cod_rol


class TestMantenimientoBDController:
    def test_pu_mant_01_vista_sin_sesion_redirige_login(self, client_mantenimiento):
        """PU-MANT-01: GET /mantenimiento sin sesión activa redirige a /login."""
        resp = client_mantenimiento.get("/mantenimiento", follow_redirects=False)
        assert resp.status_code == 302
        assert "/login" in resp.location

    def test_pu_mant_02_vista_con_sesion_admin_renderiza(self, client_mantenimiento, monkeypatch):
        """PU-MANT-02: GET /mantenimiento con sesión de administrador renderiza la vista."""
        _set_sesion(client_mantenimiento, cod_rol=1)
        monkeypatch.setattr(
            "controllers.mantenimientobd_controller.render_template",
            lambda tpl, **kw: f"RENDER:{tpl}",
        )
        resp = client_mantenimiento.get("/mantenimiento")
        assert resp.status_code == 200
        assert b"mantenimiento/mant_bd.html" in resp.data

    def test_pu_mant_03_respaldar_bd_cliente_sin_permisos_deberia_denegar(self, client_mantenimiento, monkeypatch):
        """
        PU-MANT-03 [DEFECTO CICLO 1]: GET /api/backup/automall con rol cliente (cod_rol=4)
        debería denegar acceso (403 o 302), pero carece de @requiere_permiso/@requiere_superusuario.
        """
        _set_sesion(client_mantenimiento, cod_rol=4, cedula="11111112", nombre="Cliente")
        tmp_sql = os.path.join(tempfile.gettempdir(), "dummy_backup_test.sql")
        with open(tmp_sql, "w", encoding="utf-8") as f:
            f.write("-- dummy")
        try:
            monkeypatch.setattr(
                Mantenimiento,
                "generar_respaldo",
                staticmethod(lambda db, ced: {"status": True, "filepath": tmp_sql, "filename": "backup_automall.sql"}),
            )
            monkeypatch.setattr("controllers.mantenimientobd_controller.NotificacionManager.crear", lambda **kw: None)
            resp = client_mantenimiento.get("/api/backup/automall", follow_redirects=False)
            try:
                assert resp.status_code in (302, 403)
            finally:
                resp.close()
        finally:
            if os.path.exists(tmp_sql):
                os.remove(tmp_sql)

    def test_pu_mant_04_respaldar_bd_invalida_retorna_400(self, client_mantenimiento):
        """PU-MANT-04: GET /api/backup/<db_invalida> retorna HTTP 400."""
        _set_sesion(client_mantenimiento, cod_rol=1)
        resp = client_mantenimiento.get("/api/backup/otra_bd")
        assert resp.status_code == 400
        data = resp.get_json()
        assert data["status"] == "error"

    def test_pu_mant_05_respaldar_bd_exitoso_envia_archivo_y_notifica(self, client_mantenimiento, monkeypatch):
        """PU-MANT-05: GET /api/backup/automall válido genera respaldo, notifica y retorna archivo SQL."""
        _set_sesion(client_mantenimiento, cod_rol=1)
        tmp_sql = os.path.join(tempfile.gettempdir(), "backup_automall_ok.sql")
        with open(tmp_sql, "w", encoding="utf-8") as f:
            f.write("SELECT 1;")

        notificaciones = []
        monkeypatch.setattr(
            Mantenimiento,
            "generar_respaldo",
            staticmethod(lambda db, ced: {"status": True, "filepath": tmp_sql, "filename": "backup_automall.sql"}),
        )
        monkeypatch.setattr(
            "controllers.mantenimientobd_controller.NotificacionManager.crear",
            lambda **kw: notificaciones.append(kw),
        )
        try:
            resp = client_mantenimiento.get("/api/backup/automall")
            assert resp.status_code == 200
            assert len(notificaciones) == 1
            assert "automall" in notificaciones[0]["mensaje"]
            resp.close()
        finally:
            if os.path.exists(tmp_sql):
                os.remove(tmp_sql)

    def test_pu_mant_06_restaurar_bd_sin_archivo_retorna_400(self, client_mantenimiento):
        """PU-MANT-06: POST /api/restore/automall sin backup_file retorna HTTP 400."""
        _set_sesion(client_mantenimiento, cod_rol=1)
        resp = client_mantenimiento.post("/api/restore/automall", data={})
        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"

    def test_pu_mant_07_restaurar_bd_error_modelo_retorna_codigo_error(self, client_mantenimiento, monkeypatch):
        """PU-MANT-07: POST /api/restore/<db> propaga el código de error retornado por el modelo."""
        _set_sesion(client_mantenimiento, cod_rol=1)
        monkeypatch.setattr(
            Mantenimiento,
            "restaurar_respaldo",
            staticmethod(lambda db, fs, ced: {"status": False, "message": "Base de datos no válida", "code": 400}),
        )
        resp = client_mantenimiento.post(
            "/api/restore/desconocida",
            data={"backup_file": (io.BytesIO(b"SELECT 1;"), "backup.sql")},
            content_type="multipart/form-data",
        )
        assert resp.status_code == 400
        assert resp.get_json()["status"] == "error"

    def test_pu_mant_08_restaurar_bd_exitoso_retorna_200_y_notifica(self, client_mantenimiento, monkeypatch):
        """PU-MANT-08: POST /api/restore/automall exitoso retorna HTTP 200 y crea notificación."""
        _set_sesion(client_mantenimiento, cod_rol=1)
        notificaciones = []
        monkeypatch.setattr(
            Mantenimiento,
            "restaurar_respaldo",
            staticmethod(lambda db, fs, ced: {"status": True, "message": "Base de datos 'automall' restaurada exitosamente."}),
        )
        monkeypatch.setattr(
            "controllers.mantenimientobd_controller.NotificacionManager.crear",
            lambda **kw: notificaciones.append(kw),
        )
        resp = client_mantenimiento.post(
            "/api/restore/automall",
            data={"backup_file": (io.BytesIO(b"SELECT 1;"), "backup.sql")},
            content_type="multipart/form-data",
        )
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "success"
        assert len(notificaciones) == 1


class TestMantenimientoBDModel:
    def test_pu_mant_09_obtener_ruta_ejecutable_con_env_y_fallback(self, monkeypatch):
        """PU-MANT-09: _obtener_ruta_ejecutable prioriza MYSQL_BIN_PATH y busca rutas comunes."""
        monkeypatch.setenv("MYSQL_BIN_PATH", r"C:\custom\mysql\bin")
        ruta = Mantenimiento._obtener_ruta_ejecutable("mysqldump")
        assert ruta == os.path.join(r"C:\custom\mysql\bin", "mysqldump")

        monkeypatch.delenv("MYSQL_BIN_PATH", raising=False)
        monkeypatch.setattr("models.mantenimiento.os.path.exists", lambda p: "xampp" in p)
        ruta_xampp = Mantenimiento._obtener_ruta_ejecutable("mysql")
        assert "xampp" in ruta_xampp

    def test_pu_mant_10_generar_respaldo_exitoso_y_errores(self, monkeypatch):
        """PU-MANT-10: generar_respaldo cubre éxito, FileNotFoundError y CalledProcessError."""
        monkeypatch.setattr(Mantenimiento, "_obtener_ruta_ejecutable", classmethod(lambda cls, exe: "mysqldump"))
        monkeypatch.setattr("models.mantenimiento.Bitacora.registrar", lambda *a, **kw: None)
        monkeypatch.setattr("models.mantenimiento.subprocess.run", lambda *a, **kw: MagicMock(returncode=0))
        monkeypatch.setattr("builtins.open", mock_open())

        ok = Mantenimiento.generar_respaldo("seguridad", "14094670")
        assert ok["status"] is True
        assert ok["filename"] == "backup_seguridad.sql"

        def raise_fnf(*a, **kw):
            raise FileNotFoundError("no existe")

        monkeypatch.setattr("models.mantenimiento.subprocess.run", raise_fnf)
        err_fnf = Mantenimiento.generar_respaldo("seguridad", "14094670")
        assert err_fnf["status"] is False
        assert err_fnf["code"] == 500

        def raise_cpe(*a, **kw):
            raise subprocess.CalledProcessError(1, "mysqldump")

        monkeypatch.setattr("models.mantenimiento.subprocess.run", raise_cpe)
        err_cpe = Mantenimiento.generar_respaldo("automall", "14094670")
        assert err_cpe["status"] is False
        assert err_cpe["code"] == 500

    def test_pu_mant_11_restaurar_respaldo_exitoso_y_errores(self, monkeypatch):
        """PU-MANT-11: restaurar_respaldo cubre éxito, FileNotFoundError y CalledProcessError."""
        assert Mantenimiento.restaurar_respaldo("invalida", MagicMock(), "14094670")["code"] == 400

        monkeypatch.setattr(Mantenimiento, "_obtener_ruta_ejecutable", classmethod(lambda cls, exe: "mysql"))
        monkeypatch.setattr("models.mantenimiento.Bitacora.registrar", lambda *a, **kw: None)
        monkeypatch.setattr("models.mantenimiento.subprocess.run", lambda *a, **kw: MagicMock(returncode=0))
        monkeypatch.setattr("builtins.open", mock_open(read_data="SELECT 1;"))
        monkeypatch.setattr("models.mantenimiento.os.path.exists", lambda p: True)
        monkeypatch.setattr("models.mantenimiento.os.remove", lambda p: None)

        file_storage = MagicMock()
        file_storage.filename = "backup.sql"
        ok = Mantenimiento.restaurar_respaldo("automall", file_storage, "14094670")
        assert ok["status"] is True

        def raise_fnf(*a, **kw):
            raise FileNotFoundError("mysql no encontrado")

        monkeypatch.setattr("models.mantenimiento.subprocess.run", raise_fnf)
        err_fnf = Mantenimiento.restaurar_respaldo("automall", file_storage, "14094670")
        assert err_fnf["status"] is False
        assert err_fnf["code"] == 500

        def raise_cpe(*a, **kw):
            raise subprocess.CalledProcessError(1, "mysql", stderr=b"SQL syntax error")

        monkeypatch.setattr("models.mantenimiento.subprocess.run", raise_cpe)
        err_cpe = Mantenimiento.restaurar_respaldo("automall", file_storage, "14094670")
        assert err_cpe["status"] is False
        assert "SQL syntax error" in err_cpe["message"]

    def test_pu_mant_12_restaurar_rechaza_archivo_no_sql(self):
        """
        PU-MANT-12 [DEFECTO CICLO 1]: restaurar_respaldo debería rechazar archivos sin extensión .sql
        (ej. .txt), pero actualmente no valida la extensión ni el nombre antes de guardar.
        """
        file_storage = MagicMock()
        file_storage.filename = "malicioso.txt"
        res = Mantenimiento.restaurar_respaldo("automall", file_storage, "14094670")
        assert res["status"] is False
        assert res["code"] == 400
