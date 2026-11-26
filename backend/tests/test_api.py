"""API-level tests via FastAPI's TestClient (checks the integration contract)."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
STAGES = ["sql_input", "lexical", "syntax", "semantic", "relational_algebra"]


def post(path: str, body: dict):
    return client.post(f"/api{path}", json=body)


def test_health():
    res = client.get("/api/health")
    assert res.status_code == 200 and res.json() == {"status": "ok"}


def test_default_schema_has_eight_tables():
    tables = client.get("/api/schema/default").json()["tables"]
    assert {t["name"] for t in tables} == {"students", "courses", "enrollments", "departments",
                                           "employees", "orders", "customers", "products"}


def test_compile_mysql_success_all_stages():
    res = post("/compile", {"sql": "SELECT name FROM students WHERE age > 18", "dialect": "mysql"})
    body = res.json()
    assert res.status_code == 200
    assert all(body["stage_status"][s] == "success" for s in STAGES)
    assert body["tokens"] and body["ast"]["node_type"] == "Select"
    assert body["semantic"]["valid"] is True
    assert "π" in body["relational_algebra"]["expression"]
    assert body["errors"] == []
    assert body["sql_input"]["dialect"] == "mysql" and body["sql_input"]["line_count"] == 1


def test_compile_mongodb_success_all_stages():
    res = post("/compile", {
        "sql": "db.students.find({ age: { $gt: 18 } }, { name: 1 }).sort({ name: 1 }).limit(10)",
        "dialect": "mongodb",
    })
    body = res.json()
    assert res.status_code == 200
    assert all(body["stage_status"][s] == "success" for s in STAGES)
    assert body["tokens"] and body["ast"]["label"] == "FIND"
    assert body["semantic"]["valid"] is True
    assert "σ" in body["relational_algebra"]["expression"]
    assert body["sql_input"]["dialect"] == "mongodb"


def test_compile_lexical_error_skips_later_stages():
    body = post("/compile", {"sql": "SELECT 'abc", "dialect": "mysql"}).json()
    assert body["stage_status"]["lexical"] == "error"
    assert body["stage_status"]["syntax"] == "skipped"
    assert body["tokens"] is None and body["errors"][0]["stage"] == "lexical"
    assert body["errors"][0]["line"] == 1


def test_compile_mongodb_lexical_error():
    body = post("/compile", {"sql": "db.students.find({ name: 'unterminated })", "dialect": "mongodb"}).json()
    assert body["stage_status"]["lexical"] == "error"
    assert body["errors"][0]["stage"] == "lexical"


def test_compile_syntax_error_keeps_tokens():
    body = post("/compile", {"sql": "SELECT (name FROM students", "dialect": "mysql"}).json()
    assert body["stage_status"]["lexical"] == "success"
    assert body["stage_status"]["syntax"] == "error"
    assert body["tokens"] and body["ast"] is None


def test_compile_semantic_error_keeps_ast_and_skips_ra():
    body = post("/compile", {"sql": "SELECT * FROM nope", "dialect": "mysql"}).json()
    assert body["stage_status"]["semantic"] == "error"
    assert body["stage_status"]["relational_algebra"] == "skipped"
    assert body["ast"] is not None and body["semantic"]["valid"] is False
    assert body["relational_algebra"] is None


def test_compile_empty_query_uses_shared_error_shape():
    res = post("/compile", {"sql": "   ", "dialect": "mysql"})
    assert res.status_code == 400
    err = res.json()["error"]
    assert set(err) == {"stage", "message", "line", "column", "hint"}
    assert err["stage"] == "sql_input"


def test_invalid_dialect_rejected_with_error_shape():
    res = post("/compile", {"sql": "SELECT 1", "dialect": "postgres"})
    assert res.status_code == 422 and res.json()["error"]["stage"] == "validation"


def test_compile_with_custom_schema_json_and_create_sql():
    schema = {"tables": [{"name": "pets", "columns": [{"name": "id", "data_type": "INT"}]}]}
    ok = post("/compile", {"sql": "SELECT id FROM pets", "dialect": "mysql", "schema": schema}).json()
    assert ok["stage_status"]["semantic"] == "success"
    create = {"create_sql": "CREATE TABLE toys (id INT, label VARCHAR(10));"}
    ok2 = post("/compile", {"sql": "db.toys.find({ label: 'car' })", "dialect": "mongodb",
                            "schema": create}).json()
    assert ok2["stage_status"]["semantic"] == "success"


def test_individual_stage_endpoints():
    body = {"sql": "SELECT name FROM students", "dialect": "mysql"}
    assert post("/lex", body).json()["tokens"]
    assert post("/parse", body).json()["ast"]["id"]
    assert post("/semantic", body).json()["valid"] is True
    assert post("/relational-algebra", body).json()["expression"]


def test_parse_endpoint_error_status():
    res = post("/parse", {"sql": "SELECT (a FROM t", "dialect": "mysql"})
    assert res.status_code == 400 and res.json()["error"]["stage"] == "syntax"


def test_transpile_mysql_mongodb_roundtrip():
    res = post("/transpile", {
        "sql": "SELECT name, age FROM students WHERE age > 18 LIMIT 5",
        "source_dialect": "mysql",
        "target_dialect": "mongodb",
    })
    body = res.json()
    assert res.status_code == 200
    assert set(body) == {"original", "converted", "changes", "warnings"}
    assert "db.students.find(" in body["converted"]

    back = post("/transpile", {
        "sql": body["converted"],
        "source_dialect": "mongodb",
        "target_dialect": "mysql",
    })
    assert back.status_code == 200
    assert "FROM `students`" in back.json()["converted"]


def test_optimize_endpoint():
    res = post("/optimize", {"query": "SELECT * FROM students WHERE age > 18 ORDER BY name"})
    body = res.json()
    assert res.status_code == 200
    assert body["errors"] == []
    assert body["is_optimized"] is True
    assert "LIMIT 100" in body["optimized_query"]
    assert body["complexity"]["tables"] == 1
    assert len(body["suggestions"]) >= 2


def test_cors_allows_frontend_origin():
    res = client.options("/api/compile", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_root_and_cloudflare_pages_cors():
    root = client.get("/")
    assert root.status_code == 200 and root.json()["status"] == "ok"

    res = client.options("/api/optimize", headers={
        "Origin": "https://query-studio.pages.dev",
        "Access-Control-Request-Method": "POST",
    })
    assert res.headers.get("access-control-allow-origin") == "https://query-studio.pages.dev"


def test_vercel_entrypoint_exports_app():
    from api.index import app as vercel_app
    assert vercel_app is app
