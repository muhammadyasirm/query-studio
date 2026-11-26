import {
  ArrowLeftRight,
  ArrowRight,
  BookOpen,
  Braces,
  CheckCircle2,
  Cpu,
  Database,
  GitBranch,
  Layers,
  Moon,
  Sparkles,
  Sun,
  Zap,
} from "lucide-react";
import type { Theme } from "../hooks/useTheme";
import type { Page } from "../components/Navbar";

interface Props {
  onNavigate: (page: Page) => void;
  theme: Theme;
  onToggleTheme: () => void;
}

interface ToolCard {
  id: Page;
  number: string;
  badge: string;
  title: string;
  description: string;
  snippet: string;
  features: string[];
  cta: string;
  icon: typeof Cpu;
  accentBg: string;
  accentText: string;
  accentBorder: string;
  buttonCls: string;
}

const TOOL_CARDS: ToolCard[] = [
  {
    id: "optimizer",
    number: "01",
    badge: "SQL Query Doctor",
    title: "MySQL Optimizer",
    description:
      "Diagnose SQL anti-patterns, validate syntax, compute query complexity metrics, generate CREATE INDEX hints, and auto-rewrite faster MySQL queries.",
    snippet: "SELECT * FROM users WHERE id IN (1..15)\n→ SELECT id, name ... BETWEEN 1 AND 15 LIMIT 100;",
    features: [
      "Detects SELECT *, missing WHERE, large IN, & non-SARGable filters",
      "Auto-rewritten query with Before vs. After comparison",
      "Complexity breakdown & index recommendations",
    ],
    cta: "Launch MySQL Optimizer",
    icon: Sparkles,
    accentBg: "bg-emerald-500/10 dark:bg-emerald-500/15",
    accentText: "text-emerald-700 dark:text-emerald-300",
    accentBorder: "hover:border-emerald-400/70 dark:hover:border-emerald-500/60",
    buttonCls: "bg-emerald-600 hover:bg-emerald-700 text-white",
  },
  {
    id: "mysql-compiler",
    number: "02",
    badge: "5-Stage Pipeline",
    title: "MySQL Compiler",
    description:
      "Watch every compilation phase of a MySQL query in an interactive stepper: tokenization, AST graph construction, semantic validation, and relational algebra.",
    snippet: "SELECT s.name, d.name FROM students s\nINNER JOIN departments d ON s.department_id = d.id;",
    features: [
      "Colour-coded lexical token strip & line/col table",
      "Interactive React Flow AST with collapse & node inspector",
      "Semantic checks linked to AST nodes + RA Unicode tree",
    ],
    cta: "Launch MySQL Compiler",
    icon: Cpu,
    accentBg: "bg-indigo-500/10 dark:bg-indigo-500/15",
    accentText: "text-indigo-700 dark:text-indigo-300",
    accentBorder: "hover:border-indigo-400/70 dark:hover:border-indigo-500/60",
    buttonCls: "bg-indigo-600 hover:bg-indigo-700 text-white",
  },
  {
    id: "mongodb-compiler",
    number: "03",
    badge: "MQL Engine",
    title: "MongoDB Compiler",
    description:
      "Compile MongoDB shell queries (find, aggregate, $match, $group, $lookup, distinct) through MQL lexing, AST trees, collection validation, and execution algebra.",
    snippet: "db.students.aggregate([\n  { $match: { gpa: { $gte: 3.5 } } },\n  { $group: { _id: \"$department_id\", total: { $sum: 1 } } }\n])",
    features: [
      "Tokenizes $stages, $operators, methods & JSON/MQL literals",
      "Validates collections, fields, types & $lookup targets",
      "Maps pipelines into σ, π, γ, ⟕, τ, λ algebra trees",
    ],
    cta: "Launch MongoDB Compiler",
    icon: Braces,
    accentBg: "bg-teal-500/10 dark:bg-teal-500/15",
    accentText: "text-teal-700 dark:text-teal-300",
    accentBorder: "hover:border-teal-400/70 dark:hover:border-teal-500/60",
    buttonCls: "bg-teal-600 hover:bg-teal-700 text-white",
  },
  {
    id: "converter",
    number: "04",
    badge: "Bidirectional",
    title: "MySQL ⇄ MongoDB Converter",
    description:
      "Convert queries seamlessly in both directions between MySQL SQL and MongoDB MQL — supporting SELECT, JOIN, GROUP BY, find(), aggregate(), and CRUD.",
    snippet: "MySQL: SELECT name FROM students WHERE age > 18\n⇄ MongoDB: db.students.find({ age: { $gt: 18 } }, { name: 1 })",
    features: [
      "Instant MySQL → MongoDB & MongoDB → MySQL swap",
      "Detailed transformation log & compatibility warnings",
      "One-click send output directly into the Compiler",
    ],
    cta: "Launch Converter",
    icon: ArrowLeftRight,
    accentBg: "bg-amber-500/10 dark:bg-amber-500/15",
    accentText: "text-amber-700 dark:text-amber-300",
    accentBorder: "hover:border-amber-400/70 dark:hover:border-amber-500/60",
    buttonCls: "bg-amber-600 hover:bg-amber-700 text-white",
  },
];

export function LandingPage({ onNavigate, theme, onToggleTheme }: Props) {
  const dark = theme === "dark";

  return (
    <div className="space-y-10 pb-8">
      {/* Hero */}
      <section className="relative overflow-hidden rounded-3xl border border-slate-200/90 bg-white/95 p-6 shadow-sm sm:p-10 dark:border-slate-800 dark:bg-slate-900/90">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-brand-500/10 blur-3xl dark:bg-brand-500/20"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 -left-24 h-72 w-72 rounded-full bg-emerald-500/10 blur-3xl dark:bg-emerald-500/15"
        />

        <div className="relative flex flex-col gap-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="max-w-2xl space-y-4">
            <div className="inline-flex items-center gap-2 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-200">
              <Zap className="h-3.5 w-3.5" />
              Unified MySQL &amp; MongoDB Engineering Suite
            </div>

            <h1 className="text-3xl font-extrabold tracking-tight text-slate-900 sm:text-4xl lg:text-[2.6rem] lg:leading-[1.15] dark:text-white">
              Compile, Optimize &amp; Convert{" "}
              <span className="bg-gradient-to-r from-brand-600 via-indigo-500 to-emerald-500 bg-clip-text text-transparent">
                MySQL &amp; MongoDB
              </span>{" "}
              Queries
            </h1>

            <p className="text-base leading-relaxed text-slate-600 dark:text-slate-300">
              One integrated workspace combining a 5-stage visual compiler for both{" "}
              <strong className="font-semibold text-slate-800 dark:text-slate-100">MySQL</strong> and{" "}
              <strong className="font-semibold text-slate-800 dark:text-slate-100">MongoDB</strong>,
              an intelligent{" "}
              <strong className="font-semibold text-slate-800 dark:text-slate-100">MySQL Query Optimizer</strong>{" "}
              (powered by SQL Query Doctor), and a bidirectional{" "}
              <strong className="font-semibold text-slate-800 dark:text-slate-100">MySQL ⇄ MongoDB Converter</strong>.
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <button
                onClick={() => onNavigate("optimizer")}
                className="btn btn-primary !px-5 !py-2.5 shadow-md shadow-brand-600/20"
              >
                <Sparkles className="h-4 w-4" />
                Try MySQL Optimizer
              </button>
              <button
                onClick={() => onNavigate("mysql-compiler")}
                className="btn btn-ghost !px-4 !py-2.5"
              >
                <Cpu className="h-4 w-4 text-indigo-500" />
                MySQL Compiler
              </button>
              <button
                onClick={() => onNavigate("mongodb-compiler")}
                className="btn btn-ghost !px-4 !py-2.5"
              >
                <Braces className="h-4 w-4 text-teal-500" />
                MongoDB Compiler
              </button>
              <button
                onClick={() => onNavigate("converter")}
                className="btn btn-ghost !px-4 !py-2.5"
              >
                <ArrowLeftRight className="h-4 w-4 text-amber-500" />
                Convert Queries
              </button>
              <button
                onClick={() => onNavigate("docs")}
                className="btn btn-ghost !px-4 !py-2.5"
              >
                <BookOpen className="h-4 w-4 text-brand-500" />
                Documentation
              </button>
            </div>
          </div>

          {/* Live pipeline summary card */}
          <div className="w-full max-w-md shrink-0 rounded-2xl border border-slate-200 bg-slate-50/90 p-4 dark:border-slate-800 dark:bg-slate-950/70">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                All 4 Modules Included
              </span>
              <button
                onClick={onToggleTheme}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 shadow-xs transition hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                {dark ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5 text-indigo-600" />}
                {dark ? "Dark Mode" : "Light Mode"}
              </button>
            </div>

            <div className="space-y-2">
              {TOOL_CARDS.map((card) => {
                const Icon = card.icon;
                return (
                  <button
                    key={card.id}
                    onClick={() => onNavigate(card.id)}
                    className="flex w-full items-center gap-3 rounded-xl border border-slate-200/80 bg-white p-2.5 text-left transition hover:border-brand-400 hover:shadow-xs dark:border-slate-800 dark:bg-slate-900 dark:hover:border-brand-500/60"
                  >
                    <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${card.accentBg} ${card.accentText}`}>
                      <Icon className="h-4 w-4" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-900 dark:text-white">{card.title}</p>
                      <p className="truncate text-xs text-slate-500 dark:text-slate-400">{card.badge}</p>
                    </div>
                    <ArrowRight className="h-4 w-4 text-slate-400" />
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* 4 Complete Options Grid */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-xl font-bold tracking-tight sm:text-2xl">Choose Your Workspace</h2>
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Select any of the four complete modules below to inspect, optimize, compile, or translate your queries.
            </p>
          </div>
        </div>

        <div className="grid gap-5 md:grid-cols-2">
          {TOOL_CARDS.map((card) => {
            const Icon = card.icon;
            return (
              <article
                key={card.id}
                className={`card group flex flex-col justify-between p-6 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md ${card.accentBorder}`}
              >
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <span className={`flex h-11 w-11 items-center justify-center rounded-2xl ${card.accentBg} ${card.accentText}`}>
                        <Icon className="h-5 w-5" />
                      </span>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-slate-400">{card.number}</span>
                          <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${card.accentBg} ${card.accentText}`}>
                            {card.badge}
                          </span>
                        </div>
                        <h3 className="text-lg font-bold text-slate-900 dark:text-white">{card.title}</h3>
                      </div>
                    </div>
                  </div>

                  <p className="text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                    {card.description}
                  </p>

                  <pre className="overflow-x-auto rounded-xl border border-slate-200/80 bg-slate-50 p-3 font-mono text-xs leading-relaxed text-slate-700 dark:border-slate-800 dark:bg-slate-950/80 dark:text-slate-300">
                    {card.snippet}
                  </pre>

                  <ul className="space-y-1.5 text-xs text-slate-600 dark:text-slate-300">
                    {card.features.map((feat) => (
                      <li key={feat} className="flex items-start gap-2">
                        <CheckCircle2 className={`mt-0.5 h-3.5 w-3.5 shrink-0 ${card.accentText}`} />
                        <span>{feat}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="mt-5 pt-2">
                  <button
                    onClick={() => onNavigate(card.id)}
                    className={`btn w-full justify-between !px-4 !py-2.5 ${card.buttonCls}`}
                  >
                    <span>{card.cta}</span>
                    <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      </section>

      {/* Architecture Highlights */}
      <section className="grid gap-4 sm:grid-cols-3">
        <div className="card p-5">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <Database className="h-4 w-4 text-brand-500" />
            Shared Schema Catalog
          </div>
          <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            Built-in 8-table university &amp; commerce catalog (students, courses, enrollments, departments, employees, orders, customers, products) plus custom DDL/JSON schemas.
          </p>
        </div>
        <div className="card p-5">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <GitBranch className="h-4 w-4 text-emerald-500" />
            Visual Trees &amp; Algebra
          </div>
          <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            Interactive React Flow AST and Relational Algebra operator trees with zoom, minimap, collapsible subtrees, node inspection, and formal Unicode notation.
          </p>
        </div>
        <div className="card p-5">
          <div className="mb-2 flex items-center gap-2 text-sm font-semibold">
            <Layers className="h-4 w-4 text-amber-500" />
            End-to-End Integration
          </div>
          <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-400">
            Optimize a query in SQL Query Doctor, compile it in the MySQL Compiler, convert it to MongoDB, and inspect its MQL AST — all in one unified app.
          </p>
        </div>
      </section>
    </div>
  );
}
