# Sample queries and expected behaviour

Run them from the **Example queries** dropdown or paste them. Expected results are derived from the implementation's logic; **they have not been executed in the authoring environment** (see README "Verification status"), so treat the syntax-error rows as the most likely to need adjustment for your installed sqlglot version.

| # | Query (dialect) | Lexical | Syntax | Semantic | Relational algebra |
|---|---|---|---|---|---|
| 1 | `SELECT name, age FROM students WHERE age > 18 ORDER BY name LIMIT 10;` (mysql) | ✓ tokens | ✓ Select with Where/Order/Limit | ✓ | `λ(τ(π(σ(students))))` |
| 2 | `SELECT s.name, d.name AS department FROM students s INNER JOIN departments d ON s.department_id = d.id WHERE s.gpa >= 3.5;` | ✓ | ✓ Join node | ✓ both aliases resolve | π over σ over `(ρ_s(students) ⋈ ρ_d(departments))` |
| 3 | `SELECT department_id, COUNT(*) AS total, AVG(gpa) AS avg_gpa FROM students GROUP BY department_id HAVING COUNT(*) > 5;` | COUNT/AVG = FUNCTION | ✓ | ✓ | π over σ(HAVING) over γ |
| 4 | `SELECT name FROM students WHERE department_id IN (SELECT id FROM departments WHERE budget > 100000);` | ✓ | ✓ nested Subquery | ✓ (IN subquery has 1 column) | σ node has an extra child plan; expression shows `[Q1 = …]` |
| 5 | `WITH top AS (SELECT id, name, gpa FROM students WHERE gpa > 3.7) SELECT t.name FROM top t;` | ✓ | ✓ With/CTE | ✓ | CTE inlined under ρ_t |
| 6 | `SELECT name FROM students UNION SELECT name FROM employees;` | ✓ | ✓ UNION | ✓ equal column counts | `∪` |
| 7 | `SELECT DISTINCT name FROM students ORDER BY name LIMIT 5;` | ✓ | ✓ | ✓ | δ, τ, λ |
| 8 | `SELECT * FROM students WHERE name = 'Alice;` | ✗ unterminated string, line 1 col of the opening quote | skipped | skipped | skipped |
| 9 | `SELECT (name, age FROM students;` | ✓ | ✗ missing `)` with hint | skipped | skipped |
| 10 | `SELECT * FORM students;` | ✓ | ✗ expected to fail (unexpected token) | skipped | skipped |
| 11 | `SELECT * FROM student;` | ✓ | ✓ | ✗ table `student` does not exist | skipped |
| 12 | `SELECT salary FROM students;` | ✓ | ✓ | ✗ column `salary` not found | skipped |
| 13 | `SELECT id, name FROM students s JOIN departments d ON s.department_id = d.id;` | ✓ | ✓ | ✗ `id` and `name` ambiguous | skipped |
| 14 | `SELECT * FROM students WHERE age = 'abc';` | ✓ | ✓ | ✗ numeric vs string type mismatch | skipped |
| 15 | `SELECT department_id, name, COUNT(*) FROM students GROUP BY department_id;` | ✓ | ✓ | postgres: ✗ `name` must be grouped; mysql: ⚠ warning, passes | postgres skipped; mysql computed |
| 16 | `SELECT * FROM students WHERE COUNT(*) > 1;` | ✓ | ✓ | ✗ aggregate in WHERE | skipped |
| 17 | ``SELECT `name` FROM `students`;`` (postgres) | ✗ backtick invalid in PostgreSQL | skipped | skipped | skipped |

Converter: `` SELECT `name`, IFNULL(`age`,0) FROM `students` LIMIT 5, 10 `` (mysql→postgres) → double quotes, COALESCE, `LIMIT 10 OFFSET 5`. `SELECT a || b FROM t` (postgres→mysql) → CONCAT or a warning that `||` is OR in MySQL. `FULL OUTER JOIN` (postgres→mysql) → warning.
