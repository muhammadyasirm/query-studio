# Suggested future improvements

- **Query optimisation**: push selections below joins, merge projections, constant folding, join reordering; show before/after algebra trees.
- **Physical plan**: choose operators (seq/index scan, nested-loop/hash/merge join), attach cost estimates from table statistics.
- **Execution**: load a sample SQLite/DuckDB database and run the plan, showing row counts per operator.
- **Coverage**: DML/DDL (INSERT/UPDATE/DELETE/CREATE), window frames, lateral joins, recursive CTE typing, more dialects.
- **Semantics**: richer type system (nullability, implicit-cast tables per dialect), source positions for semantic errors.
- **UX**: shareable URLs, export AST/RA as SVG/PNG, step-by-step narration, editor with real language-server diagnostics.
