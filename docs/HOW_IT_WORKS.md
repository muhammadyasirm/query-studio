# How it works (for the report / viva)

A database engine turns SQL text into an executable plan in phases. This tool exposes the front half.

1. **SQL input** – validation (not empty, ≤ 20,000 chars) and statistics.
2. **Lexical analysis (scanner)** – characters → tokens (keyword, identifier, operator, literal, punctuation, function). We wrap sqlglot's dialect tokenizer, recompute line/column from character offsets, and run a pre-scan that detects unterminated strings/comments and invalid characters. MySQL backticks and PostgreSQL double quotes are both identifiers; a backtick is a lexical error in PostgreSQL.
3. **Syntax analysis (parser)** – tokens → tree according to the SQL grammar (sqlglot's recursive-descent parser). We convert its expression tree to a clean JSON AST (`id, node_type, label, value, children`), grouping the SELECT list and ordering clauses canonically. Parse errors carry line/column and a hint.
4. **Semantic analysis** – meaning, checked against a catalog. We build scopes (FROM/JOIN sources, CTEs, derived tables, outer scopes for correlated subqueries), then verify tables and columns exist, aliases resolve, unqualified columns are unambiguous, comparisons and arithmetic are type-compatible, non-aggregated columns are in GROUP BY (an error in PostgreSQL, a warning in MySQL), aggregates are not in WHERE, function arities are right, and set-operation / IN-subquery shapes match. Each check is linked to an AST node id.
5. **Relational algebra (logical IR)** – FROM → relations (ρ for aliases), JOIN → ⋈ (⟕ ⟖ ⟗ outer, × cross), WHERE → σ, GROUP BY/aggregates → γ, HAVING → σ above γ, SELECT list → π, DISTINCT → δ, ORDER BY → τ, LIMIT → λ, set operations → ∪ ∩ −. CTEs are inlined; subquery plans hang off the σ/π node. A recursive printer produces the formal expression.
6. **Transpiler** – sqlglot parses with the source dialect and generates with the target dialect. We then diff text/AST features to list changes (quoting, IFNULL→COALESCE, `||`↔CONCAT, LIMIT forms, casts, ILIKE, rewritten functions) and add warnings for constructs that cannot be translated exactly (FULL JOIN in MySQL, INTERSECT/EXCEPT versions, DISTINCT ON, boolean semantics).

The pipeline stops at the first failing stage, marks later stages `skipped`, and still returns earlier results so the UI can show partial progress.
