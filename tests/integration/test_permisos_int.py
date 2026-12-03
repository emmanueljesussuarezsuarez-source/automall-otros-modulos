import pytest
from controllers.permisos_controller import permisos_bp
from flask import Flask, Blueprint, session
from utils import permisos as permisos_utils

@pytest.fixture
def app():
    app = Flask(__name__)
    app.secret_key = "clave-solo-para-pruebas"
    app.config["TESTING"] = True

    @app.route("/")
    def index():
        return "Inicio"

    auth_bp = Blueprint("auth", __name__)

    @auth_bp.route("/login")
    def login():
        return "Login"

    app.register_blueprint(auth_bp)
    app.register_blueprint(permisos_bp)

    return app


def test_usuario_sin_rol_es_redirigido_al_login(app):
    @permisos_utils.requiere_permiso("Bancos", "p_leer")
    def funcion_protegida():
        return "Acceso permitido"

    with app.test_request_context("/"):
        session.clear()

        respuesta = funcion_protegida()

        assert respuesta.status_code == 302
        assert respuesta.location.endswith("/login")


def test_usuario_sin_permiso_es_rechazado(app, monkeypatch):
    monkeypatch.setattr(
        permisos_utils.Permiso,
        "verificar_acceso",
        lambda *args: False
    )

    @permisos_utils.requiere_permiso("Bancos", "p_eliminar")
    def funcion_protegida():
        return "Acceso permitido"

    with app.test_request_context("/"):
        session["cod_rol"] = 2

        respuesta = funcion_protegida()

        assert respuesta.status_code == 302
        assert respuesta.location.endswith("/")


def test_usuario_con_permiso_puede_acceder(app, monkeypatch):
    monkeypatch.setattr(
        permisos_utils.Permiso,
        "verificar_acceso",
        lambda *args: True
    )

    @permisos_utils.requiere_permiso("Bancos", "p_leer")
    def funcion_protegida():
        return "Acceso permitido"

    with app.test_request_context("/"):
        session["cod_rol"] = 2

        respuesta = funcion_protegida()

        assert respuesta == "Acceso permitido"


def test_tipo_de_permiso_invalido_es_rechazado(app, monkeypatch):
    def verificacion_no_deberia_ejecutarse(*args):
        pytest.fail("No debería consultar los permisos con un tipo inválido")

    monkeypatch.setattr(
        permisos_utils.Permiso,
        "verificar_acceso",
        verificacion_no_deberia_ejecutarse
    )

    @permisos_utils.requiere_permiso("Bancos", "p_invalido")
    def funcion_protegida():
        return "Acceso permitido"

    with app.test_request_context("/"):
        session["cod_rol"] = 2

        respuesta = funcion_protegida()

        assert respuesta.status_code == 302
        assert respuesta.location.endswith("/")


def test_solo_superusuario_puede_gestionar(app):
    @permisos_utils.requiere_superusuario
    def gestionar():
        return "Gestión permitida"

    with app.test_request_context("/"):
        session["cod_rol"] = 1
        assert gestionar() == "Gestión permitida"

    with app.test_request_context("/"):
        session["cod_rol"] = 2

        respuesta = gestionar()

        assert respuesta.status_code == 302
        assert respuesta.location.endswith("/")
