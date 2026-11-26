import type { Dialect, StageKey, TokenCategory } from "../types/api";

export const DIALECTS: { value: Dialect; label: string }[] = [
  { value: "mysql", label: "MySQL" },
  { value: "mongodb", label: "MongoDB" },
];
export const dialectLabel = (d: Dialect) => (d === "mysql" ? "MySQL" : "MongoDB");

export const STEPS: { key: StageKey; title: string; short: string }[] = [
  { key: "sql_input", title: "Query Input", short: "Input" },
  { key: "lexical", title: "Lexical Analysis", short: "Lexer" },
  { key: "syntax", title: "Syntax Analysis", short: "Parser" },
  { key: "semantic", title: "Semantic Analysis", short: "Semantics" },
  { key: "relational_algebra", title: "Relational Algebra", short: "Algebra" },
];

// Full class strings so Tailwind can see them.
export const CATEGORY_STYLES: Record<TokenCategory, { chip: string; label: string }> = {
  KEYWORD: { chip: "bg-blue-100 text-blue-800 dark:bg-blue-500/20 dark:text-blue-300", label: "Keyword" },
  IDENTIFIER: { chip: "bg-violet-100 text-violet-800 dark:bg-violet-500/20 dark:text-violet-300", label: "Identifier" },
  OPERATOR: { chip: "bg-rose-100 text-rose-800 dark:bg-rose-500/20 dark:text-rose-300", label: "Operator" },
  LITERAL_STRING: { chip: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300", label: "String" },
  LITERAL_NUMBER: { chip: "bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300", label: "Number" },
  PUNCTUATION: { chip: "bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200", label: "Punctuation" },
  FUNCTION: { chip: "bg-cyan-100 text-cyan-800 dark:bg-cyan-500/20 dark:text-cyan-300", label: "Function" },
};

export const SQL_KEYWORDS = new Set([
  "SELECT", "FROM", "WHERE", "GROUP", "BY", "HAVING", "ORDER", "LIMIT", "OFFSET", "JOIN",
  "INNER", "LEFT", "RIGHT", "FULL", "OUTER", "CROSS", "ON", "USING", "AS", "AND", "OR", "NOT",
  "IN", "BETWEEN", "LIKE", "ILIKE", "IS", "NULL", "DISTINCT", "UNION", "INTERSECT", "EXCEPT",
  "ALL", "WITH", "RECURSIVE", "CASE", "WHEN", "THEN", "ELSE", "END", "EXISTS", "ASC", "DESC",
  "TRUE", "FALSE", "INTERVAL", "CAST", "OVER", "PARTITION", "INSERT", "INTO", "VALUES",
  "UPDATE", "SET", "DELETE", "DB",
]);

export const MQL_KEYWORDS = new Set([
  "db", "true", "false", "null", "find", "findOne", "aggregate",
  "countDocuments", "distinct", "sort", "limit", "skip", "project",
  "insertOne", "insertMany", "updateOne", "updateMany", "deleteOne", "deleteMany",
]);

export interface ExampleQuery { label: string; group: string; sql: string }

export const COMPILER_EXAMPLES: ExampleQuery[] = [
  { group: "Valid", label: "Simple SELECT", sql: "SELECT name, age\nFROM students\nWHERE age > 18\nORDER BY name\nLIMIT 10;" },
  { group: "Valid", label: "JOIN", sql: "SELECT s.name, d.name AS department\nFROM students s\nINNER JOIN departments d ON s.department_id = d.id\nWHERE s.gpa >= 3.5;" },
  { group: "Valid", label: "GROUP BY / HAVING", sql: "SELECT department_id, COUNT(*) AS total, AVG(gpa) AS avg_gpa\nFROM students\nGROUP BY department_id\nHAVING COUNT(*) > 5;" },
  { group: "Valid", label: "Subquery", sql: "SELECT name\nFROM students\nWHERE department_id IN (\n  SELECT id FROM departments WHERE budget > 100000\n);" },
  { group: "Valid", label: "CTE (WITH)", sql: "WITH top_students AS (\n  SELECT id, name, gpa FROM students WHERE gpa > 3.7\n)\nSELECT t.name, e.course_id\nFROM top_students t\nJOIN enrollments e ON e.student_id = t.id;" },
  { group: "Valid", label: "UNION", sql: "SELECT name FROM students\nUNION\nSELECT name FROM employees;" },
  { group: "Errors", label: "Lexical: unterminated string", sql: "SELECT * FROM students WHERE name = 'Alice;" },
  { group: "Errors", label: "Syntax: missing parenthesis", sql: "SELECT (name, age FROM students WHERE age > 18;" },
  { group: "Errors", label: "Syntax: misspelled FROM", sql: "SELECT * FORM students WHERE age > 18;" },
  { group: "Errors", label: "Semantic: unknown table", sql: "SELECT * FROM student WHERE age > 18;" },
  { group: "Errors", label: "Semantic: unknown column", sql: "SELECT salary FROM students;" },
  { group: "Errors", label: "Semantic: ambiguous column", sql: "SELECT id, name\nFROM students s\nJOIN departments d ON s.department_id = d.id;" },
  { group: "Errors", label: "Semantic: type mismatch", sql: "SELECT * FROM students WHERE age = 'abc';" },
  { group: "Errors", label: "Semantic: GROUP BY violation", sql: "SELECT department_id, name, COUNT(*)\nFROM students\nGROUP BY department_id;" },
];

export const MONGODB_EXAMPLES: ExampleQuery[] = [
  {
    group: "Valid",
    label: "Simple find() + sort + limit",
    sql: "db.students.find(\n  { age: { $gt: 18 } },\n  { name: 1, age: 1 }\n).sort({ name: 1 }).limit(10)",
  },
  {
    group: "Valid",
    label: "Aggregation ($match + $group)",
    sql: "db.students.aggregate([\n  { $match: { gpa: { $gte: 3.5 } } },\n  { $group: { _id: \"$department_id\", total: { $sum: 1 }, avg_gpa: { $avg: \"$gpa\" } } },\n  { $sort: { total: -1 } }\n])",
  },
  {
    group: "Valid",
    label: "$lookup Join + $project",
    sql: "db.students.aggregate([\n  { $lookup: { from: \"departments\", localField: \"department_id\", foreignField: \"id\", as: \"dept\" } },\n  { $match: { gpa: { $gte: 3.2 } } },\n  { $project: { name: 1, gpa: 1, dept: 1 } }\n])",
  },
  {
    group: "Valid",
    label: "Logical $and / $or filter",
    sql: "db.orders.find({\n  $and: [\n    { total_amount: { $gte: 100 } },\n    { status: { $in: [\"paid\", \"shipped\"] } }\n  ]\n}).limit(20)",
  },
  {
    group: "Valid",
    label: "countDocuments()",
    sql: "db.students.countDocuments({ age: { $gte: 20 } })",
  },
  {
    group: "Valid",
    label: "distinct() field",
    sql: "db.students.distinct(\"department_id\", { gpa: { $gt: 3.0 } })",
  },
  {
    group: "Errors",
    label: "Lexical: unterminated string",
    sql: "db.students.find({ name: 'Alice })",
  },
  {
    group: "Errors",
    label: "Syntax: missing closing brace",
    sql: "db.students.find({ age: { $gt: 18 })",
  },
  {
    group: "Errors",
    label: "Semantic: unknown collection",
    sql: "db.student.find({ age: { $gt: 18 } })",
  },
  {
    group: "Errors",
    label: "Semantic: unknown field",
    sql: "db.students.find({ salary: { $gt: 5000 } })",
  },
  {
    group: "Errors",
    label: "Semantic: type mismatch",
    sql: "db.students.find({ age: { $gt: \"abc\" } })",
  },
];

export const OPTIMIZER_EXAMPLES: ExampleQuery[] = [
  {
    group: "Needs Optimization",
    label: "SELECT * + Large IN + ORDER BY",
    sql: "SELECT * FROM users\nWHERE id IN (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15)\nORDER BY name;",
  },
  {
    group: "Needs Optimization",
    label: "SELECT * on students without LIMIT",
    sql: "SELECT * FROM students\nWHERE gpa > 3.5\nORDER BY enrolled_on DESC;",
  },
  {
    group: "Critical Issues",
    label: "DELETE missing WHERE clause",
    sql: "DELETE FROM students;",
  },
  {
    group: "Critical Issues",
    label: "Leading wildcard LIKE '%...'",
    sql: "SELECT id, name, email\nFROM customers\nWHERE email LIKE '%gmail.com';",
  },
  {
    group: "Needs Optimization",
    label: "Non-SARGable function in WHERE",
    sql: "SELECT id, name, hire_date\nFROM employees\nWHERE YEAR(hire_date) = 2024;",
  },
  {
    group: "Needs Optimization",
    label: "Multi-table join missing aliases",
    sql: "SELECT students.name, departments.name, courses.title\nFROM students\nJOIN departments ON students.department_id = departments.id\nJOIN courses ON departments.id = courses.department_id;",
  },
  {
    group: "Errors",
    label: "Invalid MySQL syntax",
    sql: "SELECT FROM students WHERE id = 1;",
  },
];

export const CONVERTER_EXAMPLES: Record<Dialect, ExampleQuery[]> = {
  mysql: [
    { group: "MySQL", label: "SELECT + WHERE + ORDER + LIMIT", sql: "SELECT name, age, gpa\nFROM students\nWHERE age > 18 AND gpa >= 3.2\nORDER BY name ASC\nLIMIT 10;" },
    { group: "MySQL", label: "GROUP BY + Aggregates", sql: "SELECT department_id, COUNT(*) AS total, AVG(gpa) AS avg_gpa\nFROM students\nWHERE age >= 18\nGROUP BY department_id\nHAVING COUNT(*) > 2\nORDER BY total DESC;" },
    { group: "MySQL", label: "JOIN two tables", sql: "SELECT s.name, d.name\nFROM students s\nINNER JOIN departments d ON s.department_id = d.id\nWHERE s.gpa >= 3.5;" },
    { group: "MySQL", label: "IN + LIKE + BETWEEN", sql: "SELECT name, price\nFROM products\nWHERE category IN ('electronics', 'books') AND price BETWEEN 10 AND 200;" },
    { group: "MySQL", label: "UPDATE / DELETE", sql: "UPDATE students SET gpa = 3.9 WHERE id = 42;" },
  ],
  mongodb: [
    { group: "MongoDB", label: "find() + filter + sort + limit", sql: "db.students.find(\n  { age: { $gte: 18 }, gpa: { $gt: 3.0 } },\n  { name: 1, age: 1, gpa: 1 }\n).sort({ name: 1 }).limit(10)" },
    { group: "MongoDB", label: "aggregate() $match + $group", sql: "db.students.aggregate([\n  { $match: { age: { $gte: 18 } } },\n  { $group: { _id: \"$department_id\", total: { $sum: 1 }, avg_gpa: { $avg: \"$gpa\" } } },\n  { $sort: { total: -1 } },\n  { $limit: 5 }\n])" },
    { group: "MongoDB", label: "aggregate() $lookup Join", sql: "db.students.aggregate([\n  { $lookup: { from: \"departments\", localField: \"department_id\", foreignField: \"id\", as: \"dept\" } },\n  { $match: { gpa: { $gte: 3.5 } } }\n])" },
    { group: "MongoDB", label: "countDocuments() + distinct()", sql: "db.orders.countDocuments({ status: \"paid\", total_amount: { $gte: 100 } })" },
    { group: "MongoDB", label: "updateMany() with $set", sql: "db.students.updateMany({ department_id: 2 }, { $set: { gpa: 3.8 } })" },
  ],
};
