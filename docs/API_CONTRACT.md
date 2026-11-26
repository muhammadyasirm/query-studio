# API Contract

Backend `http://localhost:8000`, frontend `http://localhost:5173` (CORS allowed). All endpoints are under `/api`, JSON only, **snake_case**. Dialects are exactly `"mysql"` or `"postgres"`.

**Error shape (every error):**
```json
{"error": {"stage": "syntax", "message": "Syntax error: Expecting )", "line": 1, "column": 8, "hint": "A closing parenthesis ')' is missing or parentheses are unbalanced."}}
```
`stage` is one of `sql_input | lexical | syntax | semantic | relational_algebra | transpile | schema | validation | server | network` (`network` is produced client-side only). Status codes: 400 stage failure, 422 invalid request body, 500 unexpected.

## Shared structures
| Name | Shape |
|---|---|
| Token | `{type, value, line, column, category}`; category ∈ KEYWORD, IDENTIFIER, OPERATOR, LITERAL_STRING, LITERAL_NUMBER, PUNCTUATION, FUNCTION |
| AST node | `{id, node_type, label, value?, children[]}` (unique string ids) |
| Semantic check | `{status: "pass"\|"fail"\|"warn", message, node_id?}` |
| RA node | `{id, operator, symbol, args: string[], children[]}` |

## POST /api/compile
Request (`schema` optional: `{"tables":[...]}` or `{"create_sql":"CREATE TABLE ..."}`):
```json
{"sql": "SELECT name FROM students WHERE age > 18", "dialect": "mysql"}
```
Response (stages that failed/skipped have `null` results):
```json
{
  "sql_input": {"sql": "SELECT name FROM students WHERE age > 18", "length": 40, "line_count": 1, "dialect": "mysql"},
  "tokens": [{"type": "SELECT", "value": "SELECT", "line": 1, "column": 1, "category": "KEYWORD"}],
  "ast": {"id": "n1", "node_type": "Select", "label": "SELECT", "value": null, "children": ["..."]},
  "semantic": {"valid": true,
    "checks": [{"status": "pass", "message": "Table 'students' exists in the catalog", "node_id": "n6"}],
    "errors": [], "warnings": [],
    "resolved_columns": [{"column": "students.name", "table": "students", "data_type": "VARCHAR(100)", "node_id": "n3"}]},
  "relational_algebra": {"tree": {"id": "ra4", "operator": "projection", "symbol": "π", "args": ["name"], "children": ["..."]},
                          "expression": "π_{name}(σ_{age > 18}(students))"},
  "stage_status": {"sql_input": "success", "lexical": "success", "syntax": "success", "semantic": "success", "relational_algebra": "success"},
  "errors": []
}
```
If a stage fails: it is `"error"`, later ones `"skipped"`, earlier results are still returned, and `errors[]` holds an error-shape object (without the outer `error` key).

## Stage endpoints (same request body as /compile)
| Endpoint | 200 response |
|---|---|
| POST /api/lex | `{"tokens": [Token]}` |
| POST /api/parse | `{"ast": AstNode}` |
| POST /api/semantic | `{valid, checks[], errors[], warnings[], resolved_columns[]}` (200 even when `valid` is false) |
| POST /api/relational-algebra | `{"tree": RaNode, "expression": string}` |

A failing stage returns HTTP 400 with the error shape.

## POST /api/transpile
```json
{"sql": "SELECT IFNULL(`age`, 0) FROM `students` LIMIT 5, 10", "source_dialect": "mysql", "target_dialect": "postgres"}
```
```json
{"original": "SELECT IFNULL(`age`, 0) FROM `students` LIMIT 5, 10",
 "converted": "SELECT\n  COALESCE(\"age\", 0)\nFROM \"students\"\nLIMIT 10\nOFFSET 5",
 "changes": ["Backtick-quoted identifiers converted to double-quoted identifiers", "IFNULL() replaced with COALESCE()", "LIMIT offset, count rewritten as LIMIT count OFFSET offset"],
 "warnings": []}
```
(Exact converted text depends on the installed sqlglot version.)

## GET /api/schema/default
`{"tables": [{"name": "students", "columns": [{"name": "id", "data_type": "INT", "primary_key": true, "nullable": false, "foreign_key": null}]}]}`

## GET /api/health
`{"status": "ok"}`
