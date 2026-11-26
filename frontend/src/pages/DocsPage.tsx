import {
  ArrowLeftRight,
  BookOpen,
  Braces,
  CheckCircle2,
  Cpu,
  Database,
  GitBranch,
  Keyboard,
  Sparkles,
} from "lucide-react";
import type { Page } from "../components/Navbar";

interface Props {
  onNavigate: (page: Page) => void;
}

const COMPILER_STAGES = [
  {
    step: "01",
    name: "Query Input",
    summary:
      "Validates non-empty input (up to 20,000 characters), counts lines/length, and routes to the MySQL or MongoDB engine.",
  },
  {
    step: "02",
    name: "Lexical Analysis (Lexer)",
    summary:
      "Splits raw text into categorized tokens (Keyword, Identifier, Operator, String, Number, Punctuation, Function) and catches unterminated strings, unclosed comments, or invalid characters with exact line:column positions.",
  },
  {
    step: "03",
    name: "Syntax Analysis (Parser & AST)",
    summary:
      "Builds an interactive Abstract Syntax Tree (AST). MySQL uses sqlglot; MongoDB parses db.<collection>.<method>(...) including find(), findOne(), aggregate([...]), countDocuments(), and distinct().",
  },
  {
    step: "04",
    name: "Semantic Analysis",
    summary:
      "Verifies tables/collections, columns/fields, aliases, ambiguity, type compatibility (numeric vs string vs date), GROUP BY rules, and $lookup targets against the shared catalog — linking each check to its AST node.",
  },
  {
    step: "05",
    name: "Relational Algebra",
    summary:
      "Converts the validated query into a visual operator tree and formal Unicode expression: R (Relation), ρ (Rename), σ (Selection), π (Projection), ⋈ / ⟕ (Join), γ (Aggregation), δ (Distinct), τ (Sort), λ (Limit).",
  },
];

const OPTIMIZER_RULES = [
  {
    name: "Avoid SELECT *",
    severity: "Medium",
    action: "Auto-rewrite",
    desc: "Replaces SELECT * with explicit catalog or referenced columns to cut I/O and enable covering indexes.",
  },
  {
    name: "Missing WHERE in DELETE / UPDATE",
    severity: "High",
    action: "Warning",
    desc: "Flags DELETE FROM or UPDATE statements without a WHERE clause to prevent full-table data loss.",
  },
  {
    name: "Sequential IN (...) → BETWEEN",
    severity: "Medium",
    action: "Auto-rewrite",
    desc: "Rewrites IN lists with >10 consecutive integers into BETWEEN low AND high for faster B-Tree range scans.",
  },
  {
    name: "ORDER BY without LIMIT",
    severity: "Low",
    action: "Auto-rewrite",
    desc: "Appends LIMIT 100 when sorting without a bound, limiting MySQL filesort memory and latency.",
  },
  {
    name: "Redundant DISTINCT on Primary Key",
    severity: "Low",
    action: "Auto-rewrite",
    desc: "Removes unnecessary DISTINCT when filtering on a unique id = <number> predicate.",
  },
  {
    name: "Missing Table Aliases (>2 tables)",
    severity: "Low",
    action: "Auto-rewrite",
    desc: "Adds explicit AS a, AS b, AS c aliases in multi-table joins for clarity and disambiguation.",
  },
  {
    name: "Leading Wildcard LIKE '%...'",
    severity: "High",
    action: "Warning + Hint",
    desc: "Warns that leading '%' disables B-Tree indexes and suggests prefix search or a FULLTEXT index.",
  },
  {
    name: "Non-SARGable WHERE Functions",
    severity: "Medium",
    action: "Warning",
    desc: "Detects YEAR(), MONTH(), DAY(), LOWER(), UPPER(), DATE() around columns in WHERE that block index lookup.",
  },
  {
    name: "WHERE Index Recommendations",
    severity: "Low",
    action: "Index DDL",
    desc: "Generates ready-to-use CREATE INDEX statements for columns filtered in WHERE / AND / OR predicates.",
  },
];

const CONVERSION_MAP = [
  { mysql: "SELECT cols FROM t WHERE ...", mongo: "db.t.find(filter, projection)" },
  { mysql: "ORDER BY / LIMIT / OFFSET", mongo: ".sort({...}).limit(n).skip(m) or $sort / $limit / $skip" },
  { mysql: "SELECT COUNT(*) FROM t WHERE ...", mongo: "db.t.countDocuments(filter)" },
  { mysql: "SELECT DISTINCT col FROM t", mongo: 'db.t.distinct("col", filter)' },
  { mysql: "JOIN ... ON a = b", mongo: "$lookup (+ $unwind for INNER JOIN)" },
  { mysql: "GROUP BY + SUM / AVG / COUNT", mongo: "$group with _id, $sum, $avg, $min, $max" },
  { mysql: "HAVING cond", mongo: "Post-$group $match stage" },
  { mysql: "INSERT / UPDATE / DELETE", mongo: "insertOne/Many, updateMany ($set), deleteMany" },
];

const SEVERITY_BADGE: Record<string, string> = {
  High: "bg-rose-100 text-rose-800 dark:bg-rose-500/20 dark:text-rose-300",
  Medium: "bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300",
  Low: "bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:text-sky-300",
};

export function DocsPage({ onNavigate }: Props) {
  return (
    <div className="space-y-8 pb-8">
      {/* Header */}
      <section className="card p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">
              <BookOpen className="h-3.5 w-3.5" />
              Documentation &amp; Reference
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
              How QueryStudio Works
            </h1>
            <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              A concise guide to the 5-stage MySQL &amp; MongoDB compiler pipeline, the 9 rule-based MySQL Query Doctor optimizations, and bidirectional MySQL ⇄ MongoDB query conversion.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button onClick={() => onNavigate("optimizer")} className="btn btn-ghost text-xs">
              <Sparkles className="h-3.5 w-3.5 text-emerald-500" />
              Optimizer
            </button>
            <button onClick={() => onNavigate("mysql-compiler")} className="btn btn-ghost text-xs">
              <Cpu className="h-3.5 w-3.5 text-indigo-500" />
              MySQL Compiler
            </button>
            <button onClick={() => onNavigate("mongodb-compiler")} className="btn btn-ghost text-xs">
              <Braces className="h-3.5 w-3.5 text-teal-500" />
              MongoDB Compiler
            </button>
            <button onClick={() => onNavigate("converter")} className="btn btn-ghost text-xs">
              <ArrowLeftRight className="h-3.5 w-3.5 text-amber-500" />
              Converter
            </button>
          </div>
        </div>

        {/* Quick Section Links */}
        <div className="mt-5 flex flex-wrap gap-2 border-t border-slate-200 pt-4 text-xs dark:border-slate-800">
          <a href="#compiler-steps" className="rounded-lg bg-slate-100 px-3 py-1.5 font-medium hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700">
            1. Compilation Steps
          </a>
          <a href="#optimizer-rules" className="rounded-lg bg-slate-100 px-3 py-1.5 font-medium hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700">
            2. MySQL Optimizer Rules
          </a>
          <a href="#conversion-rules" className="rounded-lg bg-slate-100 px-3 py-1.5 font-medium hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700">
            3. MySQL ⇄ MongoDB Mapping
          </a>
          <a href="#tips" className="rounded-lg bg-slate-100 px-3 py-1.5 font-medium hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700">
            4. Schema &amp; Shortcuts
          </a>
        </div>
      </section>

      {/* Section 1: Compilation Pipeline */}
      <section id="compiler-steps" className="space-y-4 scroll-mt-20">
        <div className="flex items-center gap-2">
          <GitBranch className="h-5 w-5 text-brand-500" />
          <h2 className="text-xl font-bold">1. Compilation Pipeline (MySQL &amp; MongoDB)</h2>
        </div>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Both the <strong>MySQL Compiler</strong> and <strong>MongoDB Compiler</strong> run queries sequentially through 5 stages. If any stage fails, later stages are skipped and the error pinpoints the exact stage, line, column, and fix hint.
        </p>

        <div className="grid gap-3 md:grid-cols-5">
          {COMPILER_STAGES.map((st) => (
            <div key={st.step} className="card flex flex-col gap-2 p-4">
              <div className="flex items-center justify-between">
                <span className="rounded-lg bg-brand-50 px-2 py-0.5 font-mono text-xs font-bold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
                  Step {st.step}
                </span>
                <CheckCircle2 className="h-4 w-4 text-emerald-500" />
              </div>
              <h3 className="text-sm font-bold">{st.name}</h3>
              <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                {st.summary}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Section 2: MySQL Optimizer Rules */}
      <section id="optimizer-rules" className="space-y-4 scroll-mt-20">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-5 w-5 text-emerald-500" />
            <h2 className="text-xl font-bold">2. MySQL Optimizer Rules (SQL Query Doctor)</h2>
          </div>
          <span className="rounded-full bg-slate-100 px-3 py-1 font-mono text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            Complexity = tables + joins×2 + subqueries×3 + where_clauses
          </span>
        </div>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          The optimizer validates MySQL syntax with <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-xs dark:bg-slate-800">sqlglot</code> and chains 9 diagnostic &amp; rewrite rules in order. Each rewrite feeds into the next rule so multiple fixes accumulate cleanly.
        </p>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {OPTIMIZER_RULES.map((r) => (
            <div key={r.name} className="card flex flex-col justify-between gap-2 p-4">
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${SEVERITY_BADGE[r.severity]}`}>
                    {r.severity}
                  </span>
                  <span className="rounded-md border border-slate-200 px-2 py-0.5 font-mono text-[11px] text-slate-600 dark:border-slate-700 dark:text-slate-300">
                    {r.action}
                  </span>
                </div>
                <h3 className="text-sm font-bold">{r.name}</h3>
                <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">{r.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Section 3: MySQL <-> MongoDB Conversion */}
      <section id="conversion-rules" className="space-y-4 scroll-mt-20">
        <div className="flex items-center gap-2">
          <ArrowLeftRight className="h-5 w-5 text-amber-500" />
          <h2 className="text-xl font-bold">3. MySQL ⇄ MongoDB Conversion Mapping</h2>
        </div>

        <div className="card overflow-x-auto">
          <table className="w-full text-left text-xs sm:text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500 dark:border-slate-800 dark:bg-slate-950/60">
              <tr>
                <th className="p-3.5 font-semibold">MySQL Construct</th>
                <th className="p-3.5 font-semibold">MongoDB (MQL) Equivalent</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {CONVERSION_MAP.map((row) => (
                <tr key={row.mysql}>
                  <td className="p-3.5 font-mono text-indigo-700 dark:text-indigo-300">{row.mysql}</td>
                  <td className="p-3.5 font-mono text-emerald-700 dark:text-emerald-300">{row.mongo}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Section 4: Schema & Shortcuts */}
      <section id="tips" className="grid gap-4 sm:grid-cols-2 scroll-mt-20">
        <div className="card space-y-2 p-5">
          <div className="flex items-center gap-2 text-sm font-bold">
            <Database className="h-4 w-4 text-brand-500" />
            Built-in &amp; Custom Schema Catalog
          </div>
          <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">
            Semantic analysis checks queries against 8 sample tables/collections (<code>students</code>, <code>courses</code>, <code>enrollments</code>, <code>departments</code>, <code>employees</code>, <code>orders</code>, <code>customers</code>, <code>products</code>). You can also supply custom <code>CREATE TABLE</code> DDL or JSON schema inside the Compiler&apos;s Schema viewer.
          </p>
        </div>

        <div className="card space-y-2 p-5">
          <div className="flex items-center gap-2 text-sm font-bold">
            <Keyboard className="h-4 w-4 text-emerald-500" />
            Shortcuts &amp; Cross-Tool Workflow
          </div>
          <ul className="space-y-1 text-xs text-slate-600 dark:text-slate-300">
            <li>• Press <kbd className="rounded border px-1.5 py-0.5 font-mono text-[11px]">Ctrl</kbd>+<kbd className="rounded border px-1.5 py-0.5 font-mono text-[11px]">Enter</kbd> in any editor to Compile, Optimize, or Convert immediately.</li>
            <li>• Use <strong>Inspect in MySQL Compiler</strong> from the Optimizer, or <strong>Compile</strong> directly from Converter output.</li>
            <li>• Switch between <strong>Light</strong> and <strong>Dark</strong> themes anytime with one click in the top bar.</li>
          </ul>
        </div>
      </section>
    </div>
  );
}
