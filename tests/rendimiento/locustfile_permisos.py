import os
import re
import sys
import time
import random
import threading
from collections import defaultdict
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
    "email": "prueba@gmail.com",  # Debe tener cod_rol == 1 (@requiere_superusuario)
    "password": "12345678",
}

CAPTCHA_CODE = "ABCD"

# Locks por rol para que 2 usuarios concurrentes no sobrescriban el mismo rol a la vez
_LOCKS_POR_ROL = defaultdict(threading.Lock)


def _obtener_ruta_endpoint(endpoint: str, default: str) -> str:
    for rule in app.url_map.iter_rules():
        if rule.endpoint == endpoint:
            return rule.rule
    return default


RUTA_GESTIONAR = _obtener_ruta_endpoint("permisos.gestionar", "/permisos/gestionar")


def _obtener_cookie_captcha() -> str:
    """Genera una cookie de sesión firmada por Flask con un CAPTCHA válido."""
    si = SecureCookieSessionInterface()
    serializer = si.get_signing_serializer(app)
    return serializer.dumps({
        "captcha_codigo": CAPTCHA_CODE,
        "captcha_tiempo": time.time(),
    })


def extraer_roles(html: str):
    """Extrae los cod_rol disponibles en el <select name='cod_rol'>."""
    bloque = re.search(
        r'<select[^>]*name=["\']cod_rol["\'][^>]*>(.*?)</select>',
        html,
        re.IGNORECASE | re.DOTALL,
    )
    if not bloque:
        return []
    valores = re.findall(r'<option[^>]*value=["\'](\d+)["\']', bloque.group(1))
    return [v.strip() for v in valores if v.strip()]


def extraer_permisos_checkboxes(html: str):
    """
    Extrae de la matriz HTML:
      - todos: todos los valores 'cod_modulo-cod_accion' disponibles
      - marcados: los que actualmente tienen el atributo checked
    """
    inputs = re.findall(
        r'<input[^>]*name=["\']permisos_activos["\'][^>]*>',
        html,
        re.IGNORECASE | re.DOTALL,
    )
    todos = []
    marcados = []
    for tag in inputs:
        m_val = re.search(r'value=["\'](\d+-\d+)["\']', tag, re.IGNORECASE)
        if m_val:
            val = m_val.group(1)
            todos.append(val)
            if re.search(r'\bchecked\b', tag, re.IGNORECASE):
                marcados.append(val)
    return todos, marcados


class UsuarioPermisos(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.roles_todos = []
        self.roles_editables = []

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

        # Verificar acceso de Superusuario y cargar lista de roles
        with self.client.get(
            RUTA_GESTIONAR,
            name=f"GET {RUTA_GESTIONAR} (init)",
            catch_response=True,
        ) as r_init:
            if r_init.status_code != 200:
                r_init.failure(f"HTTP {r_init.status_code} cargando permisos")
                raise StopUser()
            if "Acceso restringido solo para Super Usuarios" in r_init.text or "Gestión de Permisos por Rol" not in r_init.text:
                r_init.failure("Acceso denegado: el usuario de prueba necesita cod_rol == 1")
                raise StopUser()
            self.roles_todos = extraer_roles(r_init.text)
            # Nunca modificar el rol 1 (Superusuario) durante las pruebas de escritura
            self.roles_editables = [r for r in self.roles_todos if r != "1"]
            r_init.success()

    # ==========================================================================
    # CASO 1: Vistas principales (Selector inicial y Matriz por Rol)
    # ==========================================================================
    @task(3)
    def ver_selector_roles(self):
        with self.client.get(
            RUTA_GESTIONAR,
            name=f"GET {RUTA_GESTIONAR}",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200 and "Gestión de Permisos por Rol" in resp.text:
                roles = extraer_roles(resp.text)
                if roles:
                    self.roles_todos = roles
                    self.roles_editables = [r for r in roles if r != "1"]
                resp.success()
            else:
                resp.failure(f"Error cargando selector de permisos: HTTP {resp.status_code}")

    @task(4)
    def ver_matriz_permisos_rol(self):
        if not self.roles_todos:
            return
        cod_rol = random.choice(self.roles_todos)
        with self.client.get(
            f"{RUTA_GESTIONAR}?cod_rol={cod_rol}",
            name=f"GET {RUTA_GESTIONAR}?cod_rol=[id]",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200 and "tablaPermisos" in resp.text:
                resp.success()
            else:
                resp.failure(f"Error cargando matriz del rol #{cod_rol}: HTTP {resp.status_code}")

    # ==========================================================================
    # CASO 2: Caso Negativo Controlado (Datos inválidos / Rollback seguro)
    # ==========================================================================
    @task(1)
    def sincronizar_permisos_formato_invalido(self):
        """Envía formato inválido para verificar que el rollback evita fallos 500."""
        with self.client.post(
            RUTA_GESTIONAR,
            data={
                "id_rol_actual": "999999",
                "permisos_activos": ["FORMATO_INVALIDO"],
            },
            name=f"POST {RUTA_GESTIONAR} (validacion_error)",
            catch_response=True,
        ) as resp:
            if resp.status_code == 200 and "Error al procesar la actualización" in resp.text:
                resp.success()
            else:
                resp.failure(f"Se esperaba mensaje de error controlado, HTTP {resp.status_code}")

    # ==========================================================================
    # CASO 3: Flujo Transaccional Completo (Leer Matriz -> Modificar -> Restaurar)
    # ==========================================================================
    @task(2)
    def flujo_actualizar_y_restaurar_permisos(self):
        if not self.roles_editables:
            return

        cod_rol = random.choice(self.roles_editables)
        with _LOCKS_POR_ROL[cod_rol]:
            # 1. Consultar matriz actual para guardar copia exacta de los permisos originales
            resp_get = self.client.get(
                f"{RUTA_GESTIONAR}?cod_rol={cod_rol}",
                name=f"GET {RUTA_GESTIONAR}?cod_rol=[id] (flujo)",
            )
            if resp_get.status_code != 200 or "tablaPermisos" not in resp_get.text:
                return

            todos_permisos, permisos_originales = extraer_permisos_checkboxes(resp_get.text)
            if not todos_permisos:
                return

            # Construir lista modificada (agrega 1 no marcado, o quita 1 temporalmente)
            no_marcados = [p for p in todos_permisos if p not in permisos_originales]
            if no_marcados:
                permisos_nuevos = permisos_originales + [random.choice(no_marcados)]
            else:
                permisos_nuevos = permisos_originales[:-1]

            try:
                # 2. Guardar nueva matriz de permisos
                with self.client.post(
                    RUTA_GESTIONAR,
                    data={
                        "id_rol_actual": cod_rol,
                        "permisos_activos": permisos_nuevos,
                    },
                    name=f"POST {RUTA_GESTIONAR} (actualizar)",
                    catch_response=True,
                ) as resp_post:
                    if resp_post.status_code == 200 and "Matriz de permisos actualizada con éxito" in resp_post.text:
                        resp_post.success()
                    else:
                        resp_post.failure(f"Falló actualización de permisos para rol #{cod_rol}: HTTP {resp_post.status_code}")
            finally:
                # 3. Restaurar exactamente los permisos originales del rol
                with self.client.post(
                    RUTA_GESTIONAR,
                    data={
                        "id_rol_actual": cod_rol,
                        "permisos_activos": permisos_originales,
                    },
                    name=f"POST {RUTA_GESTIONAR} (restaurar)",
                    catch_response=True,
                ) as resp_restore:
                    if resp_restore.status_code == 200 and "Matriz de permisos actualizada con éxito" in resp_restore.text:
                        resp_restore.success()
                    else:
                        resp_restore.failure(f"No se pudieron restaurar permisos del rol #{cod_rol}")