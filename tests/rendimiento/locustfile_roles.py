import os
import re
import sys
import time
import random
import string
from flask.sessions import SecureCookieSessionInterface
from locust import HttpUser, task, between
from locust.exception import StopUser

# Agrega automáticamente la raíz del proyecto (donde está app.py) al sys.path
_dir_actual = os.path.dirname(os.path.abspath(__file__))
while _dir_actual != os.path.dirname(_dir_actual):
    if os.path.exists(os.path.join(_dir_actual, "app.py")):
        if _dir_actual not in sys.path:
            sys.path.insert(0, _dir_actual)
        break
    _dir_actual = os.path.dirname(_dir_actual)

from app import app

# ==============================================================================
# CONFIGURACIÓN DE DATOS DE PRUEBA
# ==============================================================================
CREDENCIALES = {
    "email": "prueba@gmail.com",
    "password": "12345678",
}

CAPTCHA_CODE = "ABCD"


def _obtener_ruta_endpoint(endpoint: str, default: str) -> str:
    for rule in app.url_map.iter_rules():
        if rule.endpoint == endpoint:
            return rule.rule
    return default


RUTA_GESTION = _obtener_ruta_endpoint("roles_crud.gestion_roles", "/roles/gestion")
PREFIJO_BP = RUTA_GESTION[:-len("/roles/gestion")] if RUTA_GESTION.endswith("/roles/gestion") else ""
RUTA_EDITAR = f"{PREFIJO_BP}/roles/editar"
RUTA_ELIMINAR = f"{PREFIJO_BP}/roles/eliminar"


def _obtener_cookie_captcha() -> str:
    """Genera una cookie de sesión firmada por Flask con un CAPTCHA válido."""
    si = SecureCookieSessionInterface()
    serializer = si.get_signing_serializer(app)
    return serializer.dumps({
        "captcha_codigo": CAPTCHA_CODE,
        "captcha_tiempo": time.time(),
    })


def extraer_ids_existentes(html: str) -> set:
    """Captura los cod_rol reales desde los botones data-id de #tablaRoles para nunca tocarlos."""
    ids_protegidos = set()
    filas = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.IGNORECASE | re.DOTALL)
    for fila in filas:
        if "RolTest_" in fila or "RolEdit_" in fila:
            continue
        m = re.search(r'class=["\'][^"\']*btn-editar-rol[^"\']*["\'][^>]*data-id=["\'](\d+)["\']', fila, re.IGNORECASE | re.DOTALL)
        if not m:
            m = re.search(r'data-id=["\'](\d+)["\']', fila, re.IGNORECASE)
        if m:
            ids_protegidos.add(int(m.group(1)))
    return ids_protegidos


def extraer_id_por_nombre(html: str, nombre_buscado: str):
    """Extrae el data-id exactamente de la fila <tr> del rol recién creado."""
    filas = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.IGNORECASE | re.DOTALL)
    for fila in filas:
        if nombre_buscado in fila:
            m = re.search(r'data-id=["\'](\d+)["\']', fila, re.IGNORECASE)
            if m:
                return int(m.group(1))
            m_badge = re.search(r'>\s*#(\d+)\s*<', fila)
            if m_badge:
                return int(m_badge.group(1))
    return None


class UsuarioRoles(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.roles_protegidos = set()

        self.client.cookies.clear()
        payload_login = {**CREDENCIALES, "captcha": CAPTCHA_CODE}
        with self.client.post(
            "/login",
            json=payload_login,
            cookies={"session": _obtener_cookie_captcha()},
            headers={"Content-Type": "application/json"},
            name="POST /login",
            catch_response=True,
        ) as resp:
            try:
                if resp.status_code == 200 and resp.json().get("status") == "success":
                    resp.success()
                else:
                    resp.failure(f"Login fallido: {resp.text}")
                    raise StopUser()
            except StopUser:
                raise
            except Exception as e:
                resp.failure(f"Respuesta de login no es JSON válido: {e}")
                raise StopUser()

        # Verificar acceso real a la tabla de roles y guardar los IDs protegidos
        with self.client.get(
            RUTA_GESTION,
            name=f"GET {RUTA_GESTION} (init)",
            catch_response=True,
        ) as r_init:
            if r_init.status_code != 200 or "tablaRoles" not in r_init.text:
                r_init.failure(f"Sin acceso a Gestión de Roles (HTTP {r_init.status_code}): verifica permisos del usuario")
                raise StopUser()
            self.roles_protegidos = extraer_ids_existentes(r_init.text)
            r_init.success()

    @task(4)
    def listar_roles(self):
        with self.client.get(RUTA_GESTION, name=f"GET {RUTA_GESTION}", catch_response=True) as resp:
            if resp.status_code == 200 and "tablaRoles" in resp.text:
                resp.success()
            else:
                resp.failure(f"HTTP {resp.status_code} listando roles (¿sin permiso?)")

    @task(1)
    def validacion_rol_corto(self):
        """Caso negativo controlado: nombre < 2 caracteres debe devolver 400."""
        with self.client.post(
            RUTA_GESTION,
            data={"nombre_rol": "A", "descripcion_rol": "Prueba invalida", "estatus": "1"},
            name=f"POST {RUTA_GESTION} (validacion_400)",
            catch_response=True,
        ) as resp:
            if resp.status_code == 400:
                resp.success()
            else:
                resp.failure(f"Se esperaba 400 y devolvió {resp.status_code}")

    @task(3)
    def flujo_crud_rol(self):
        sufijo = "".join(random.choices(string.ascii_uppercase, k=6)) + str(random.randint(100, 999))
        nombre = f"RolTest_{sufijo}"

        # 1. Crear rol temporal (POST form)
        with self.client.post(
            RUTA_GESTION,
            data={
                "nombre_rol": nombre,
                "descripcion_rol": "Rol temporal prueba Locust",
                "estatus": "1",
            },
            name=f"POST {RUTA_GESTION} (crear)",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200 or resp.json().get("status") != "success":
                resp.failure(f"Error creando rol: HTTP {resp.status_code} - {resp.text}")
                return
            resp.success()

        # 2. Consultar listado para obtener SOLO el ID del rol temporal recién creado
        resp_lista = self.client.get(RUTA_GESTION, name=f"GET {RUTA_GESTION}")
        if resp_lista.status_code != 200 or "tablaRoles" not in resp_lista.text:
            return

        cod_rol = extraer_id_por_nombre(resp_lista.text, nombre)
        if not cod_rol:
            return

        # Salvaguarda absoluta: jamás editar/eliminar un rol preexistente
        if cod_rol in self.roles_protegidos:
            return

        try:
            # 3. Editar el rol temporal
            nombre_editado = f"RolEdit_{sufijo}"
            with self.client.post(
                f"{RUTA_EDITAR}/{cod_rol}",
                data={
                    "nombre_rol": nombre_editado,
                    "descripcion_rol": "Rol temporal editado Locust",
                    "estatus": "1",
                },
                name=f"POST {RUTA_EDITAR}/[id]",
                catch_response=True,
            ) as resp_edit:
                if resp_edit.status_code == 200 and resp_edit.json().get("status") == "success":
                    resp_edit.success()
                else:
                    resp_edit.failure(f"Error editando rol #{cod_rol}: {resp_edit.text}")
        finally:
            # 4. Eliminar (desactivar estatus = 0) el rol temporal
            with self.client.post(
                f"{RUTA_ELIMINAR}/{cod_rol}",
                name=f"POST {RUTA_ELIMINAR}/[id]",
                catch_response=True,
            ) as resp_del:
                if resp_del.status_code == 200 and resp_del.json().get("status") == "success":
                    resp_del.success()
                else:
                    resp_del.failure(f"Error eliminando rol #{cod_rol}: {resp_del.text}")