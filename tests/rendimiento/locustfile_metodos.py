import os
import re
import sys
import time
import random
import string
from flask.sessions import SecureCookieSessionInterface
from locust import HttpUser, task, between

# Agrega automáticamente la raíz del proyecto (donde está app.py) al sys.path
_dir_actual = os.path.dirname(os.path.abspath(__file__))
while _dir_actual != os.path.dirname(_dir_actual):
    if os.path.exists(os.path.join(_dir_actual, "app.py")):
        if _dir_actual not in sys.path:
            sys.path.insert(0, _dir_actual)
        break
    _dir_actual = os.path.dirname(_dir_actual)

from app import app

CREDENCIALES = {
    "email": "prueba@gmail.com",
    "password": "12345678",
}

CAPTCHA_CODE = "ABCD"


def _obtener_cookie_captcha() -> str:
    """Genera una cookie de sesión firmada por Flask con un CAPTCHA válido."""
    si = SecureCookieSessionInterface()
    serializer = si.get_signing_serializer(app)
    return serializer.dumps({
        "captcha_codigo": CAPTCHA_CODE,
        "captcha_tiempo": time.time(),
    })


def extraer_id_por_nombre(html, nombre_buscado, prefijo_ruta="/metodos-pago"):
    filas = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.IGNORECASE | re.DOTALL)
    for fila in filas:
        if nombre_buscado in fila:
            for patron in (
                rf"{re.escape(prefijo_ruta)}/(?:editar|eliminar)/(\d+)",
                r'data-(?:id|cod|codigo)[a-z_-]*=["\'](\d+)["\']',
                r'onclick=["\'][^"\']*\(\s*(\d+)',
                r"<td[^>]*>\s*#?(\d+)\s*</td>",
            ):
                m = re.search(patron, fila, re.IGNORECASE)
                if m:
                    return int(m.group(1))

    pos = html.find(nombre_buscado)
    if pos != -1:
        ventana = html[max(0, pos - 400): pos + 600]
        for patron in (
            rf"{re.escape(prefijo_ruta)}/(?:editar|eliminar)/(\d+)",
            r'data-(?:id|cod|codigo)[a-z_-]*=["\'](\d+)["\']',
            r'onclick=["\'][^"\']*\(\s*(\d+)',
        ):
            m = re.search(patron, ventana, re.IGNORECASE)
            if m:
                return int(m.group(1))
    return None


class UsuarioMetodosPago(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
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
            except Exception as e:
                resp.failure(f"Respuesta de login no es JSON válido: {e}")

    @task(4)
    def listar_metodos(self):
        with self.client.get("/metodos-pago/gestion", name="GET /metodos-pago/gestion", catch_response=True) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"HTTP {resp.status_code} listando métodos de pago")

    @task(1)
    def validacion_metodo_corto(self):
        """Caso negativo controlado: nombre < 2 caracteres debe devolver 400."""
        with self.client.post(
            "/metodos-pago/gestion",
            data={"nombre_metodo": "X", "requiere_referencia": "0", "estado": "Activo"},
            name="POST /metodos-pago/gestion (validacion_400)",
            catch_response=True,
        ) as resp:
            if resp.status_code == 400:
                resp.success()
            else:
                resp.failure(f"Se esperaba 400 y devolvió {resp.status_code}")

    @task(3)
    def flujo_crud_metodo(self):
        sufijo = "".join(random.choices(string.ascii_uppercase, k=6)) + str(random.randint(100, 999))
        nombre = f"MetodoTest_{sufijo}"

        # 1. Crear método (POST form)
        with self.client.post(
            "/metodos-pago/gestion",
            data={"nombre_metodo": nombre, "requiere_referencia": "1", "estado": "Activo"},
            name="POST /metodos-pago/gestion (crear)",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200 or resp.json().get("status") != "success":
                resp.failure(f"Error creando método: HTTP {resp.status_code} - {resp.text}")
                return
            resp.success()

        # 2. Consultar listado para obtener el ID recién creado
        resp_lista = self.client.get("/metodos-pago/gestion", name="GET /metodos-pago/gestion")
        if resp_lista.status_code != 200:
            return
        cod_metodo = extraer_id_por_nombre(resp_lista.text, nombre, "/metodos-pago")
        if not cod_metodo:
            return

        # 3. Editar método
        nombre_editado = f"MetodoEdit_{sufijo}"
        with self.client.post(
            f"/metodos-pago/editar/{cod_metodo}",
            data={"nombre_metodo": nombre_editado, "requiere_referencia": "0", "estado": "Activo"},
            name="POST /metodos-pago/editar/[id]",
            catch_response=True,
        ) as resp_edit:
            if resp_edit.status_code == 200 and resp_edit.json().get("status") == "success":
                resp_edit.success()
            else:
                resp_edit.failure(f"Error editando método #{cod_metodo}: {resp_edit.text}")

        # 4. Eliminar (desactivar) método de prueba
        with self.client.post(
            f"/metodos-pago/eliminar/{cod_metodo}",
            name="POST /metodos-pago/eliminar/[id]",
            catch_response=True,
        ) as resp_del:
            if resp_del.status_code == 200 and resp_del.json().get("status") == "success":
                resp_del.success()
            else:
                resp_del.failure(f"Error eliminando método #{cod_metodo}: {resp_del.text}")