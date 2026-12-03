"""
Prepara la BD (usuarios temporales admin y cliente, archivos SQL de muestra)
y genera AutoMall_1_3_Local.postman_environment.json listo para Postman.
"""
import json
import os
import sys
import time
from flask.sessions import SecureCookieSessionInterface
from werkzeug.security import generate_password_hash

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app import app
from models.db import ConexionBD


def make_cookie(data: dict) -> str:
    si = SecureCookieSessionInterface()
    serializer = si.get_signing_serializer(app)
    return serializer.dumps(data)


def main():
    base_dir = os.path.dirname(__file__)

    # 1. Crear usuarios temporales para Postman (Admin y Cliente)
    conn = ConexionBD.obtener_conexion_seguridad()
    cur = conn.cursor()
    usuarios = [
        ("99554433", "PostmanAdmin", "Test", "postman_admin@automall.com", "PostmanAdmin1*", 1),
        ("88554433", "PostmanCliente", "Test", "postman_cliente@automall.com", "PostmanClient1*", 4),
    ]
    for ced, nom, ape, cor, pwd, rol in usuarios:
        cur.execute("DELETE FROM t_bitacora WHERE cedula_usuario = %s", (ced,))
        cur.execute("DELETE FROM t_det_repuesta WHERE cedula_usuario = %s", (ced,))
        cur.execute("DELETE FROM t_usuario WHERE cedula_usuario = %s OR correo = %s", (ced, cor))
        cur.execute(
            "INSERT INTO t_usuario (cedula_usuario, nombre, apellido, telefono, direccion, correo, password, cod_rol) "
            "VALUES (%s, %s, %s, '04141112233', 'Sede AutoMall 123', %s, %s, %s)",
            (ced, nom, ape, cor, generate_password_hash(pwd), rol),
        )
    conn.commit()
    cur.close()
    conn.close()

    # 2. Archivos de muestra para POST /api/restore/<db_name> en Postman gráfico
    with open(os.path.join(base_dir, "sample_restore_inocuo.sql"), "w", encoding="utf-8") as f:
        f.write("-- Respaldo inocuo de prueba Postman\nSELECT 1;\n")
    with open(os.path.join(base_dir, "sample_restore_vacio.sql"), "w", encoding="utf-8") as f:
        f.write("")
    with open(os.path.join(base_dir, "sample_invalido.txt"), "w", encoding="utf-8") as f:
        f.write("archivo no sql")

    # 3. Cookie CAPTCHA firmada
    cookie_captcha = make_cookie({"captcha_codigo": "ABCD", "captcha_tiempo": time.time() + 86400})

    # 4. Guardar environment JSON
    env_path = os.path.join(base_dir, "AutoMall_1_3_Local.postman_environment.json")
    env_data = {
        "id": "automall-1-3-local-env",
        "name": "AutoMall 1.3 Local",
        "values": [
            {"key": "base_url", "value": "http://127.0.0.1:5000", "enabled": True},
            {"key": "admin_email", "value": "postman_admin@automall.com", "enabled": True},
            {"key": "admin_password", "value": "PostmanAdmin1*", "enabled": True},
            {"key": "cliente_email", "value": "postman_cliente@automall.com", "enabled": True},
            {"key": "cliente_password", "value": "PostmanClient1*", "enabled": True},
            {"key": "cookie_captcha", "value": cookie_captcha, "enabled": True},
            {"key": "cookie_admin", "value": "", "enabled": True},
            {"key": "cookie_cliente", "value": "", "enabled": True},
        ],
        "_postman_variable_scope": "environment",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/environment.json",
    }
    with open(env_path, "w", encoding="utf-8") as f:
        json.dump(env_data, f, ensure_ascii=False, indent=2)

    print("✓ Entorno Postman 1.3 preparado correctamente:")
    print(f"  Environment: {env_path}")
    print("  Archivos de prueba en tests/postman/: sample_restore_inocuo.sql, sample_restore_vacio.sql, sample_invalido.txt")


if __name__ == "__main__":
    main()
