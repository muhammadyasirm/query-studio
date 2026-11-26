"""Unit tests for MySQL & MongoDB compiler stages, MySQL optimizer, and MySQL <-> MongoDB transpiler."""
import pytest

from app.core.catalog import categorize, resolve_catalog, schema_from_create_sql
from app.core.errors import PipelineError
from app.core.lexer import tokenize
from app.core.mongodb import analyze_mql, build_mql_ra, parse_mql
from app.core.optimizer import SQLAnalyzer, optimize_mysql
from app.core.parser import parse_sql
from app.core.relational_algebra import build_relational_algebra
from app.core.semantic import analyze
from app.core.transpiler import transpile_sql


def semantic(sql: str, dialect: str = "mysql"):
    return analyze(parse_sql(sql, dialect), resolve_catalog(None, dialect), dialect)


def ra(sql: str, dialect: str = "mysql"):
    return build_relational_algebra(parse_sql(sql, dialect), dialect)


def flatten(node):
    yield node
    for child in node.children:
        yield from flatten(child)


# ---------------- MySQL lexer ----------------
def test_lexer_basic_categories():
    tokens = tokenize("SELECT COUNT(*) FROM students WHERE name = 'Al' AND age > 18", "mysql")
    cats = {t.category for t in tokens}
    assert tokens[0].category == "KEYWORD" and tokens[0].value.upper() == "SELECT"
    assert any(t.category == "FUNCTION" and t.value.upper() == "COUNT" for t in tokens)
    assert any(t.category == "LITERAL_STRING" and t.value == "'Al'" for t in tokens)
    assert any(t.category == "LITERAL_NUMBER" and t.value == "18" for t in tokens)
    assert {"PUNCTUATION", "OPERATOR", "IDENTIFIER"} <= cats


def test_lexer_mysql_backtick_identifier():
    tokens = tokenize("SELECT `name` FROM students", "mysql")
    assert any(t.value == "`name`" and t.category == "IDENTIFIER" for t in tokens)


def test_lexer_positions_multiline():
    tokens = tokenize("SELECT a\nFROM t", "mysql")
    from_token = next(t for t in tokens if t.value.upper() == "FROM")
    assert (from_token.line, from_token.column) == (2, 1)


def test_lexer_unterminated_string_reports_position():
    with pytest.raises(PipelineError) as err:
        tokenize("SELECT 'abc", "mysql")
    assert err.value.stage == "lexical"
    assert (err.value.line, err.value.column) == (1, 8)


def test_lexer_unterminated_block_comment():
    with pytest.raises(PipelineError):
        tokenize("SELECT 1 /* oops", "mysql")


# ---------------- MongoDB lexer, parser, semantic, RA ----------------
def test_mongodb_lexer_tokens():
    tokens = tokenize('db.students.find({ age: { $gt: 18 } }).sort({ name: 1 })', "mongodb")
    assert any(t.value == "db" and t.category == "KEYWORD" for t in tokens)
    assert any(t.value == "find" and t.category == "FUNCTION" for t in tokens)
    assert any(t.value == "$gt" and t.category == "OPERATOR" for t in tokens)
    assert any(t.value == "18" and t.category == "LITERAL_NUMBER" for t in tokens)


def test_mongodb_parser_find_and_aggregate():
    parsed = parse_mql("db.students.find({ age: { $gt: 18 } }, { name: 1, age: 1 }).sort({ name: 1 }).limit(10)")
    assert parsed.collection == "students"
    assert parsed.method == "find"
    assert parsed.ast.label == "FIND"
    nodes = list(flatten(parsed.ast))
    assert len({n.id for n in nodes}) == len(nodes) == parsed.node_count

    agg = parse_mql(
        'db.students.aggregate([{ $match: { gpa: { $gte: 3.5 } } }, '
        '{ $group: { _id: "$department_id", total: { $sum: 1 } } }])'
    )
    assert agg.method == "aggregate"
    assert any(n.label == "$group" for n in flatten(agg.ast))


def test_mongodb_rejects_sql_input():
    with pytest.raises(PipelineError) as err:
        parse_mql("SELECT * FROM students")
    assert err.value.stage == "syntax"


def test_mongodb_semantic_validation():
    catalog = resolve_catalog(None, "mysql")
    ok = analyze_mql(parse_mql("db.students.find({ age: { $gt: 18 } }, { name: 1 })"), catalog)
    assert ok.valid
    assert any(r.column == "students.age" for r in ok.resolved_columns)

    bad_col = analyze_mql(parse_mql("db.nope.find({ age: 10 })"), catalog)
    assert not bad_col.valid and "nope" in bad_col.errors[0].message

    bad_field = analyze_mql(parse_mql("db.students.find({ salary: { $gt: 500 } })"), catalog)
    assert not bad_field.valid and "salary" in bad_field.errors[0].message

    bad_type = analyze_mql(parse_mql('db.students.find({ age: { $gt: "abc" } })'), catalog)
    assert not bad_type.valid


def test_mongodb_ra_conversion():
    parsed = parse_mql("db.students.find({ age: { $gt: 18 } }, { name: 1 }).sort({ name: 1 }).limit(5)")
    res = build_mql_ra(parsed)
    assert all(sym in res.expression for sym in ("σ", "π", "τ", "λ"))
    assert "students" in res.expression

    agg = parse_mql(
        'db.students.aggregate(['
        '{ $lookup: { from: "departments", localField: "department_id", foreignField: "id", as: "dept" } },'
        '{ $group: { _id: "$department_id", total: { $sum: 1 } } }'
        '])'
    )
    agg_ra = build_mql_ra(agg)
    assert "⟕" in agg_ra.expression and "γ" in agg_ra.expression


# ---------------- MySQL parser ----------------
def test_parser_ast_shape_and_unique_ids():
    parsed = parse_sql("SELECT a, b FROM t WHERE a > 1 ORDER BY b LIMIT 5", "mysql")
    nodes = list(flatten(parsed.ast))
    assert parsed.ast.node_type == "Select"
    assert len({n.id for n in nodes}) == len(nodes) == parsed.node_count
    assert any(n.label == "WHERE" for n in nodes)
    assert any(n.node_type == "Column" and n.value == "a" for n in nodes)


def test_parser_union_and_cte():
    union = parse_sql("SELECT id FROM students UNION SELECT id FROM employees", "mysql")
    assert union.ast.label == "UNION"
    cte = parse_sql("WITH t AS (SELECT id FROM students) SELECT id FROM t", "mysql")
    assert any(n.label == "WITH" for n in flatten(cte.ast))


def test_parser_syntax_error_has_stage_and_hint():
    with pytest.raises(PipelineError) as err:
        parse_sql("SELECT (name FROM students", "mysql")
    assert err.value.stage == "syntax" and err.value.hint


def test_parser_rejects_non_select():
    with pytest.raises(PipelineError) as err:
        parse_sql("INSERT INTO t VALUES (1)", "mysql")
    assert err.value.stage == "syntax"


# ---------------- MySQL semantic ----------------
def test_semantic_valid_join_resolves_columns():
    result = semantic("SELECT s.name, d.name FROM students s JOIN departments d "
                      "ON s.department_id = d.id WHERE s.age > 18")
    assert result.valid
    assert any(rc.column == "s.name" for rc in result.resolved_columns)
    assert all(c.node_id for c in result.checks if c.status == "pass" and "resolved" in c.message)


def test_semantic_unknown_table():
    result = semantic("SELECT * FROM student")
    assert not result.valid and "student" in result.errors[0].message


def test_semantic_unknown_column():
    result = semantic("SELECT salary FROM students")
    assert not result.valid and "salary" in result.errors[0].message


def test_semantic_ambiguous_column():
    result = semantic("SELECT id FROM students s JOIN departments d ON s.department_id = d.id")
    assert not result.valid and "ambiguous" in result.errors[0].message.lower()


def test_semantic_type_mismatch():
    assert not semantic("SELECT * FROM students WHERE age = 'abc'").valid


def test_semantic_group_by_warning():
    sql = "SELECT department_id, name, COUNT(*) FROM students GROUP BY department_id"
    mysql = semantic(sql, "mysql")
    assert mysql.valid and mysql.warnings


def test_semantic_aggregate_in_where():
    assert not semantic("SELECT * FROM students WHERE COUNT(*) > 1").valid


def test_semantic_cte_and_subquery_valid():
    assert semantic("WITH t AS (SELECT id, name FROM students) SELECT name FROM t").valid
    assert semantic("SELECT name FROM students WHERE department_id IN "
                    "(SELECT id FROM departments)").valid


def test_semantic_in_subquery_must_return_one_column():
    assert not semantic("SELECT name FROM students WHERE department_id IN "
                        "(SELECT id, name FROM departments)").valid


def test_custom_schema_from_create_table():
    schema = schema_from_create_sql(
        "CREATE TABLE t (id INT PRIMARY KEY, name VARCHAR(10) NOT NULL);", "mysql")
    assert schema.tables[0].name == "t"
    assert [c.name for c in schema.tables[0].columns] == ["id", "name"]
    assert schema.tables[0].columns[0].primary_key
    assert categorize("DECIMAL(10,2)") == "numeric" and categorize("VARCHAR(5)") == "string"


# ---------------- MySQL relational algebra ----------------
def test_ra_selection_projection():
    result = ra("SELECT name, age FROM students WHERE age > 18")
    assert "σ" in result.expression and "π" in result.expression and "students" in result.expression
    assert result.tree.operator == "projection"


def test_ra_join_group_having():
    result = ra("SELECT d.name, COUNT(*) AS n FROM students s JOIN departments d "
                "ON s.department_id = d.id GROUP BY d.name HAVING COUNT(*) > 1")
    ops = {n.operator for n in flatten(result.tree)}
    assert {"join", "aggregation", "selection", "projection", "rename"} <= ops
    assert "⋈" in result.expression and "γ" in result.expression


def test_ra_distinct_sort_limit():
    result = ra("SELECT DISTINCT name FROM students ORDER BY name LIMIT 5")
    assert all(sym in result.expression for sym in ("δ", "τ", "λ"))


def test_ra_union_and_cte():
    assert "∪" in ra("SELECT id FROM students UNION SELECT id FROM employees").expression
    cte = ra("WITH t AS (SELECT id FROM students) SELECT id FROM t")
    assert "students" in cte.expression


def test_ra_subquery_in_where_attached():
    result = ra("SELECT name FROM students WHERE department_id IN (SELECT id FROM departments)")
    assert "Q1" in result.expression


# ---------------- MySQL Optimizer (SQL Query Doctor) ----------------
def test_optimizer_select_star_in_order_by():
    res = optimize_mysql("SELECT * FROM users WHERE id IN (1,2,3,4,5,6,7,8,9,10,11) ORDER BY name")
    assert not res.errors
    assert res.is_optimized
    assert "SELECT *" not in res.optimized_query
    assert "BETWEEN 1 AND 11" in res.optimized_query
    assert "LIMIT 100" in res.optimized_query
    assert len(res.warnings) >= 3
    assert res.complexity.tables == 1


def test_optimizer_missing_where_on_delete():
    res = optimize_mysql("DELETE FROM students")
    assert any("WHERE" in w for w in res.warnings)


def test_optimizer_invalid_syntax():
    res = optimize_mysql("SELECT FROM students WHERE id = 1")
    assert res.errors


def test_optimizer_complexity_joins():
    analyzer = SQLAnalyzer()
    comp = analyzer.get_query_complexity(
        "SELECT s.id, s.name FROM students s JOIN departments d ON s.department_id = d.id WHERE s.age > 18"
    )
    assert comp.tables == 2 and comp.joins == 1 and comp.conditions == 1


# ---------------- MySQL <-> MongoDB Transpiler ----------------
def test_transpile_mysql_to_mongodb_find():
    out = transpile_sql(
        "SELECT name, age FROM students WHERE age > 18 ORDER BY name LIMIT 10",
        "mysql",
        "mongodb",
    )
    assert "db.students.find(" in out.converted
    assert "$gt" in out.converted
    assert ".sort(" in out.converted and ".limit(10)" in out.converted


def test_transpile_mysql_to_mongodb_aggregate():
    out = transpile_sql(
        "SELECT department_id, COUNT(*) AS total FROM students GROUP BY department_id",
        "mysql",
        "mongodb",
    )
    assert "db.students.aggregate(" in out.converted
    assert "$group" in out.converted


def test_transpile_mongodb_to_mysql_find():
    out = transpile_sql(
        "db.students.find({ age: { $gte: 18 } }, { name: 1, age: 1 }).sort({ name: 1 }).limit(5)",
        "mongodb",
        "mysql",
    )
    assert "SELECT `name`, `age`" in out.converted
    assert "FROM `students`" in out.converted
    assert "`age` >= 18" in out.converted
    assert "LIMIT 5" in out.converted


def test_transpile_mongodb_to_mysql_aggregate():
    out = transpile_sql(
        'db.students.aggregate([{ $match: { age: { $gt: 18 } } }, '
        '{ $group: { _id: "$department_id", total: { $sum: 1 } } }])',
        "mongodb",
        "mysql",
    )
    assert "GROUP BY `department_id`" in out.converted
    assert "COUNT(*) AS `total`" in out.converted


def test_transpile_error_and_empty():
    with pytest.raises(PipelineError):
        transpile_sql("   ", "mysql", "mongodb")
    with pytest.raises(PipelineError):
        transpile_sql("SELECT (a FROM", "mysql", "mongodb")
