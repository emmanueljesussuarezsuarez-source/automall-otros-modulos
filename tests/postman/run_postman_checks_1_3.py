"""
Verifica programáticamente todas las peticiones de las colecciones Postman
de Reportes Estadísticos y Mantenimiento de Base de Datos (Ciclo 1).
"""
import os
import sys
import time
import threading
import requests
from werkzeug.serving import make_server

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app import app
from tests.postman.preparar_entorno_postman_1_3 import make_cookie, main as preparar_entorno


class ServerThread(threading.Thread):
    def __init__(self, flask_app, port=5058):
        super().__init__(daemon=True)
        self.server = make_server("127.0.0.1", port, flask_app)
        self.ctx = flask_app.app_context()
        self.ctx.push()

    def run(self):
        self.server.serve_forever()

    def shutdown(self):
        self.server.shutdown()


def _login(base_url, email, password, cookie_captcha):
    r = requests.post(
        f"{base_url}/login",
        json={"email": email, "password": password, "captcha": "ABCD"},
        cookies={"session": cookie_captcha},
        headers={"Content-Type": "application/json"},
    )
    assert r.status_code == 200 and r.json().get("status") == "success", f"Login falló: {r.text}"
    return r.cookies.get("session")


def main():
    preparar_entorno()
    app.config["TESTING"] = False
    srv = ServerThread(app, port=5058)
    srv.start()
    time.sleep(0.5)
    base_url = "http://127.0.0.1:5058"

    cookie_captcha = make_cookie({"captcha_codigo": "ABCD", "captcha_tiempo": time.time() + 86400})
    cookie_admin = _login(base_url, "postman_admin@automall.com", "PostmanAdmin1*", cookie_captcha)
    cookie_cliente = _login(base_url, "postman_cliente@automall.com", "PostmanClient1*", cookie_captcha)

    base_dir = os.path.dirname(__file__)
    resultados = []

    def check(codigo, ok, detalle):
        resultados.append((codigo, ok, detalle))
        estado = "PASS" if ok else "FAIL"
        print(f"[{estado}] {codigo}: {detalle}")

    try:
        # --- REPORTES ESTADÍSTICOS ---
        r = requests.get(f"{base_url}/reportes/estadisticas", allow_redirects=False)
        check("CB-REP-01", r.status_code == 302 and "/login" in r.headers.get("Location", ""), f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/reportes/ventas", cookies={"session": cookie_cliente}, allow_redirects=False)
        check("CB-REP-02", r.status_code == 403, f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/reportes/estadisticas", cookies={"session": cookie_admin})
        check("CB-REP-03", r.status_code == 200 and "html" in r.text.lower(), f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/reportes/ventas", cookies={"session": cookie_admin})
        j = r.json()
        check("CB-REP-04", r.status_code == 200 and "kpis" in j and "graficos" in j, f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/reportes/modulo_inexistente", cookies={"session": cookie_admin})
        check("CB-REP-05", r.status_code == 400 and r.json().get("status") is False, f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/reportes/ventas/exportar?formato=pdf", cookies={"session": cookie_admin})
        check("CB-REP-06", r.status_code == 200 and "application/pdf" in r.headers.get("Content-Type", ""), f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/reportes/citas/exportar?formato=excel", cookies={"session": cookie_admin})
        check("CB-REP-07", r.status_code == 200 and "spreadsheetml" in r.headers.get("Content-Type", ""), f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/reportes/ventas/exportar?formato=csv", cookies={"session": cookie_admin})
        check("CB-REP-08", r.status_code == 400, f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/reportes/ventas?fecha_desde=2026-12-31&fecha_hasta=2026-01-01", cookies={"session": cookie_admin})
        check("CB-REP-09", r.status_code == 400, f"Esperado 400 por fecha invertida, obtenido HTTP {r.status_code}")

        # --- MANTENIMIENTO BD ---
        r = requests.get(f"{base_url}/mantenimiento", allow_redirects=False)
        check("CB-MANT-01", r.status_code == 302 and "/login" in r.headers.get("Location", ""), f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/backup/automall", cookies={"session": cookie_cliente}, allow_redirects=False)
        check("CB-MANT-02", r.status_code == 403, f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/mantenimiento", cookies={"session": cookie_admin})
        check("CB-MANT-03", r.status_code == 200 and "html" in r.text.lower(), f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/backup/otra_bd", cookies={"session": cookie_admin})
        check("CB-MANT-04", r.status_code == 400 and r.json().get("status") == "error", f"HTTP {r.status_code}")

        r = requests.get(f"{base_url}/api/backup/automall", cookies={"session": cookie_admin})
        check("CB-MANT-05", r.status_code == 200 and "CREATE TABLE" in r.text, f"HTTP {r.status_code}")

        r = requests.post(f"{base_url}/api/restore/automall", cookies={"session": cookie_admin})
        check("CB-MANT-06", r.status_code == 400, f"HTTP {r.status_code}")

        with open(os.path.join(base_dir, "sample_invalido.txt"), "rb") as f:
            r = requests.post(f"{base_url}/api/restore/automall", cookies={"session": cookie_admin}, files={"backup_file": ("sample_invalido.txt", f)})
        check("CB-MANT-07", r.status_code == 400, f"HTTP {r.status_code}")

        with open(os.path.join(base_dir, "sample_restore_vacio.sql"), "rb") as f:
            r = requests.post(f"{base_url}/api/restore/automall", cookies={"session": cookie_admin}, files={"backup_file": ("sample_restore_vacio.sql", f)})
        check("CB-MANT-08", r.status_code == 400, f"Esperado 400 por .sql vacío, obtenido HTTP {r.status_code}")

        with open(os.path.join(base_dir, "sample_restore_inocuo.sql"), "rb") as f:
            r = requests.post(f"{base_url}/api/restore/automall", cookies={"session": cookie_admin}, files={"backup_file": ("sample_restore_inocuo.sql", f)})
        check("CB-MANT-09", r.status_code == 200 and r.json().get("status") == "success", f"HTTP {r.status_code}")

        passed = sum(1 for _, ok, _ in resultados if ok)
        print(f"\nResumen: {passed}/{len(resultados)} PASS")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
