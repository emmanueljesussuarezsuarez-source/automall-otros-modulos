"""
Genera las 2 colecciones Postman separadas por módulo para AutoMall v1.3:
  - AutoMall_Reportes_Estadisticos.postman_collection.json
  - AutoMall_Mantenimiento_BD.postman_collection.json
"""
import json
import os


def _test_event(lines):
    return [{"listen": "test", "script": {"type": "text/javascript", "exec": lines}}]


def _req(name, method, path, headers=None, body=None, tests=None, disable_cookies=True):
    url_clean = path.lstrip("/")
    path_only, _, query_str = url_clean.partition("?")
    url_obj = {
        "raw": f"{{{{base_url}}}}/{url_clean}",
        "host": ["{{base_url}}"],
        "path": [p for p in path_only.split("/") if p],
    }
    if query_str:
        url_obj["query"] = [
            {"key": kv.split("=")[0], "value": kv.split("=")[1] if "=" in kv else ""}
            for kv in query_str.split("&")
        ]

    req_obj = {
        "method": method,
        "header": headers or [],
        "url": url_obj,
    }
    if body is not None:
        req_obj["body"] = body

    item = {
        "name": name,
        "request": req_obj,
        "protocolProfileBehavior": {
            "followRedirects": False,
            "disableCookies": disable_cookies,
        },
    }
    if tests:
        item["event"] = _test_event(tests)
    return item


def _auth_item(nombre, email_var, pass_var, target_cookie_var):
    return _req(
        nombre,
        "POST",
        "/login",
        headers=[
            {"key": "Content-Type", "value": "application/json"},
            {"key": "Cookie", "value": "session={{cookie_captcha}}"},
        ],
        body={
            "mode": "raw",
            "raw": json.dumps({
                "email": f"{{{{{email_var}}}}}",
                "password": f"{{{{{pass_var}}}}}",
                "captcha": "ABCD",
            }),
        },
        tests=[
            "pm.test('Login exitoso HTTP 200', function () { pm.response.to.have.status(200); });",
            "const setCookie = pm.response.headers.get('Set-Cookie') || '';",
            "const m = setCookie.match(/session=([^;]+)/);",
            "pm.test('Se recibió cookie de sesión', function () { pm.expect(m).to.not.be.null; });",
            f"if (m) {{ pm.environment.set('{target_cookie_var}', m[1]); }}",
        ],
    )


def build_reportes_collection():
    items = [
        _auth_item("00 - Auth Admin (POST /login)", "admin_email", "admin_password", "cookie_admin"),
        _auth_item("00b - Auth Cliente (POST /login)", "cliente_email", "cliente_password", "cookie_cliente"),
        _req(
            "CB-REP-01 - GET /reportes/estadisticas sin sesión (302)",
            "GET",
            "/reportes/estadisticas",
            tests=[
                "pm.test('Redirige a /login (HTTP 302)', function () {",
                "    pm.response.to.have.status(302);",
                "    pm.expect(pm.response.headers.get('Location')).to.include('/login');",
                "});",
            ],
        ),
        _req(
            "CB-REP-02 - GET /api/reportes/ventas con rol cliente (403)",
            "GET",
            "/api/reportes/ventas",
            headers=[{"key": "Cookie", "value": "session={{cookie_cliente}}"}],
            tests=[
                "pm.test('Deniega acceso a rol cliente (HTTP 403)', function () {",
                "    pm.response.to.have.status(403);",
                "});",
            ],
        ),
        _req(
            "CB-REP-03 - GET /reportes/estadisticas como admin (200 HTML)",
            "GET",
            "/reportes/estadisticas",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Renderiza vista HTML HTTP 200', function () {",
                "    pm.response.to.have.status(200);",
                "    pm.expect(pm.response.text()).to.include('html');",
                "});",
            ],
        ),
        _req(
            "CB-REP-04 - GET /api/reportes/ventas válido (200 JSON)",
            "GET",
            "/api/reportes/ventas",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Retorna HTTP 200 con kpis, graficos y detalle_tabla', function () {",
                "    pm.response.to.have.status(200);",
                "    const json = pm.response.json();",
                "    pm.expect(json).to.have.property('kpis');",
                "    pm.expect(json).to.have.property('graficos');",
                "    pm.expect(json).to.have.property('detalle_tabla');",
                "});",
            ],
        ),
        _req(
            "CB-REP-05 - GET /api/reportes/invalido (400)",
            "GET",
            "/api/reportes/modulo_inexistente",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Rechaza módulo inválido con HTTP 400', function () {",
                "    pm.response.to.have.status(400);",
                "    pm.expect(pm.response.json().status).to.eql(false);",
                "});",
            ],
        ),
        _req(
            "CB-REP-06 - GET /api/reportes/ventas/exportar?formato=pdf (200 PDF)",
            "GET",
            "/api/reportes/ventas/exportar?formato=pdf",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Exporta PDF HTTP 200', function () {",
                "    pm.response.to.have.status(200);",
                "    pm.expect(pm.response.headers.get('Content-Type')).to.include('application/pdf');",
                "});",
            ],
        ),
        _req(
            "CB-REP-07 - GET /api/reportes/citas/exportar?formato=excel (200 XLSX)",
            "GET",
            "/api/reportes/citas/exportar?formato=excel",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Exporta Excel HTTP 200', function () {",
                "    pm.response.to.have.status(200);",
                "    pm.expect(pm.response.headers.get('Content-Type')).to.include('spreadsheetml');",
                "});",
            ],
        ),
        _req(
            "CB-REP-08 - GET /api/reportes/ventas/exportar?formato=csv inválido (400)",
            "GET",
            "/api/reportes/ventas/exportar?formato=csv",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Rechaza formato no soportado HTTP 400', function () {",
                "    pm.response.to.have.status(400);",
                "});",
            ],
        ),
        _req(
            "CB-REP-09 - GET /api/reportes/ventas con fecha_desde > fecha_hasta [DEFECTO CICLO 1]",
            "GET",
            "/api/reportes/ventas?fecha_desde=2026-12-31&fecha_hasta=2026-01-01",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Debe rechazar rango de fechas invertido con HTTP 400', function () {",
                "    pm.response.to.have.status(400);",
                "});",
            ],
        ),
    ]
    return {
        "info": {
            "name": "AutoMall 1.3 - Reportes Estadísticos",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": items,
    }


def build_mantenimiento_collection():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    items = [
        _auth_item("00 - Auth Admin (POST /login)", "admin_email", "admin_password", "cookie_admin"),
        _auth_item("00b - Auth Cliente (POST /login)", "cliente_email", "cliente_password", "cookie_cliente"),
        _req(
            "CB-MANT-01 - GET /mantenimiento sin sesión (302)",
            "GET",
            "/mantenimiento",
            tests=[
                "pm.test('Redirige a /login (HTTP 302)', function () {",
                "    pm.response.to.have.status(302);",
                "    pm.expect(pm.response.headers.get('Location')).to.include('/login');",
                "});",
            ],
        ),
        _req(
            "CB-MANT-02 - GET /api/backup/automall con rol cliente (403)",
            "GET",
            "/api/backup/automall",
            headers=[{"key": "Cookie", "value": "session={{cookie_cliente}}"}],
            tests=[
                "pm.test('Deniega acceso a rol cliente (HTTP 403)', function () {",
                "    pm.response.to.have.status(403);",
                "});",
            ],
        ),
        _req(
            "CB-MANT-03 - GET /mantenimiento como admin (200 HTML)",
            "GET",
            "/mantenimiento",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Renderiza vista HTML HTTP 200', function () {",
                "    pm.response.to.have.status(200);",
                "    pm.expect(pm.response.text()).to.include('html');",
                "});",
            ],
        ),
        _req(
            "CB-MANT-04 - GET /api/backup/otra_bd inválida (400)",
            "GET",
            "/api/backup/otra_bd",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Rechaza BD no permitida con HTTP 400', function () {",
                "    pm.response.to.have.status(400);",
                "    pm.expect(pm.response.json().status).to.eql('error');",
                "});",
            ],
        ),
        _req(
            "CB-MANT-05 - GET /api/backup/automall válido (200 SQL)",
            "GET",
            "/api/backup/automall",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Descarga respaldo SQL HTTP 200', function () {",
                "    pm.response.to.have.status(200);",
                "    pm.expect(pm.response.text()).to.include('CREATE TABLE');",
                "});",
            ],
        ),
        _req(
            "CB-MANT-06 - POST /api/restore/automall sin archivo (400)",
            "POST",
            "/api/restore/automall",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            tests=[
                "pm.test('Rechaza petición sin archivo HTTP 400', function () {",
                "    pm.response.to.have.status(400);",
                "});",
            ],
        ),
        _req(
            "CB-MANT-07 - POST /api/restore/automall archivo .txt inválido (400)",
            "POST",
            "/api/restore/automall",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            body={
                "mode": "formdata",
                "formdata": [
                    {"key": "backup_file", "type": "file", "src": os.path.join(base_dir, "sample_invalido.txt")}
                ],
            },
            tests=[
                "pm.test('Rechaza archivo sin extensión .sql con HTTP 400', function () {",
                "    pm.response.to.have.status(400);",
                "});",
            ],
        ),
        _req(
            "CB-MANT-08 - POST /api/restore/automall archivo .sql vacío [DEFECTO CICLO 1]",
            "POST",
            "/api/restore/automall",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            body={
                "mode": "formdata",
                "formdata": [
                    {"key": "backup_file", "type": "file", "src": os.path.join(base_dir, "sample_restore_vacio.sql")}
                ],
            },
            tests=[
                "pm.test('Debe rechazar archivo .sql vacío (0 bytes) con HTTP 400', function () {",
                "    pm.response.to.have.status(400);",
                "});",
            ],
        ),
        _req(
            "CB-MANT-09 - POST /api/restore/automall archivo .sql inocuo válido (200)",
            "POST",
            "/api/restore/automall",
            headers=[{"key": "Cookie", "value": "session={{cookie_admin}}"}],
            body={
                "mode": "formdata",
                "formdata": [
                    {"key": "backup_file", "type": "file", "src": os.path.join(base_dir, "sample_restore_inocuo.sql")}
                ],
            },
            tests=[
                "pm.test('Restaura SQL inocuo HTTP 200', function () {",
                "    pm.response.to.have.status(200);",
                "    pm.expect(pm.response.json().status).to.eql('success');",
                "});",
            ],
        ),
    ]
    return {
        "info": {
            "name": "AutoMall 1.3 - Mantenimiento de Base de Datos",
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": items,
    }


def main():
    base_dir = os.path.dirname(__file__)
    rep_path = os.path.join(base_dir, "AutoMall_Reportes_Estadisticos.postman_collection.json")
    mant_path = os.path.join(base_dir, "AutoMall_Mantenimiento_BD.postman_collection.json")

    with open(rep_path, "w", encoding="utf-8") as f:
        json.dump(build_reportes_collection(), f, ensure_ascii=False, indent=2)

    with open(mant_path, "w", encoding="utf-8") as f:
        json.dump(build_mantenimiento_collection(), f, ensure_ascii=False, indent=2)

    print("✓ Colecciones Postman generadas:")
    print(f"  1. {rep_path}")
    print(f"  2. {mant_path}")


if __name__ == "__main__":
    main()
