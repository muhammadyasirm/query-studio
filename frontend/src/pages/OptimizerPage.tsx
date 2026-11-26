import { useState } from "react";
import {
  AlertOctagon,
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Cpu,
  Database,
  Eraser,
  Gauge,
  KeyRound,
  Play,
  Sparkles,
  Wand2,
} from "lucide-react";
import { api, ApiError } from "../api/client";
import { OPTIMIZER_EXAMPLES } from "../constants";
import type { OptimizeResponse } from "../types/api";
import { copyText } from "../utils/clipboard";
import { SqlEditor } from "../components/SqlEditor";
import { Spinner } from "../components/Spinner";
import { useToast } from "../components/ToastProvider";

interface Props {
  onCompileMySQL: (sql: string) => void;
}

const SEVERITY_STYLE = {
  high: "border-rose-300 bg-rose-50 text-rose-800 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-200",
  medium: "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200",
  low: "border-sky-300 bg-sky-50 text-sky-800 dark:border-sky-500/40 dark:bg-sky-500/15 dark:text-sky-200",
};

export function OptimizerPage({ onCompileMySQL }: Props) {
  const toast = useToast();
  const [query, setQuery] = useState(OPTIMIZER_EXAMPLES[0].sql);
  const [result, setResult] = useState<OptimizeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [showDiff, setShowDiff] = useState(true);

  const analyze = async () => {
    if (!query.trim()) {
      toast("error", "Enter a MySQL query first.");
      return;
    }
    setLoading(true);
    try {
      const res = await api.optimize({ query, dialect: "mysql" });
      setResult(res);
      if (res.errors.length > 0) {
        toast("error", "Syntax error detected in MySQL query.");
      } else if (res.is_optimized) {
        toast("success", `Optimized with ${res.suggestions.length} recommendation(s).`);
      } else {
        toast("success", "Query analyzed.");
      }
    } catch (e) {
      toast("error", e instanceof ApiError ? e.detail.message : "Failed to optimize query.");
    } finally {
      setLoading(false);
    }
  };

  const clear = () => {
    setQuery("");
    setResult(null);
  };

  const copyOptimized = async () => {
    if (!result) return;
    const ok = await copyText(result.optimized_query);
    setCopied(ok);
    toast(ok ? "success" : "error", ok ? "Optimized query copied" : "Copy failed");
    window.setTimeout(() => setCopied(false), 1500);
  };

  const applyFormatted = () => {
    if (!result?.formatted_query) return;
    setQuery(result.formatted_query);
    toast("success", "Formatted SQL applied to editor");
  };

  const applyOptimized = () => {
    if (!result?.optimized_query) return;
    setQuery(result.optimized_query);
    toast("success", "Optimized SQL applied to editor");
  };

  return (
    <div className="space-y-4">
      {/* Header Banner */}
      <section className="card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
            <Sparkles className="h-5 w-5" />
          </span>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold">MySQL Query Optimizer</h1>
              <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300">
                SQL Query Doctor
              </span>
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Analyze MySQL queries for bad practices, complexity metrics, index hints, and automated rewrites.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Optimizer example queries"
            value=""
            className="btn btn-ghost text-xs sm:text-sm"
            onChange={(e) => {
              const ex = OPTIMIZER_EXAMPLES[Number(e.target.value)];
              if (ex) {
                setQuery(ex.sql);
                setResult(null);
              }
            }}
          >
            <option value="" disabled>Example queries…</option>
            {["Needs Optimization", "Critical Issues", "Errors"].map((grp) => (
              <optgroup key={grp} label={grp}>
                {OPTIMIZER_EXAMPLES.map((ex, i) =>
                  ex.group === grp ? (
                    <option key={ex.label} value={i}>{ex.label}</option>
                  ) : null
                )}
              </optgroup>
            ))}
          </select>
        </div>
      </section>

      {/* Input Editor */}
      <section className="card space-y-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="text-sm font-semibold">MySQL Query</label>
          <div className="flex flex-wrap items-center gap-2">
            <button className="btn btn-ghost" onClick={clear}>
              <Eraser className="h-4 w-4" />Clear
            </button>
            {result?.formatted_query && (
              <button className="btn btn-ghost" onClick={applyFormatted}>
                <Wand2 className="h-4 w-4" />Format SQL
              </button>
            )}
            <button className="btn btn-primary" onClick={analyze} disabled={loading}>
              {loading ? <Spinner /> : <Play className="h-4 w-4" />}
              Analyze &amp; Optimize
              <kbd className="hidden text-[10px] opacity-75 sm:inline">Ctrl+Enter</kbd>
            </button>
          </div>
        </div>
        <SqlEditor
          label="MySQL query to optimize"
          value={query}
          onChange={setQuery}
          onSubmit={analyze}
          rows={7}
          placeholder="SELECT * FROM users WHERE id IN (1, 2, 3, ...) ORDER BY name;"
        />
      </section>

      {/* Results */}
      {result && (
        <div className="space-y-4">
          {/* Complexity Metrics Bar */}
          {result.errors.length === 0 && (
            <section className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              {[
                { label: "Tables", value: result.complexity.tables, icon: Database },
                { label: "Joins", value: result.complexity.joins, icon: ArrowRight },
                { label: "WHERE Clauses", value: result.complexity.conditions, icon: AlertTriangle },
                { label: "Subqueries", value: result.complexity.subqueries, icon: Cpu },
                { label: "Complexity", value: result.complexity.score, icon: Gauge },
              ].map(({ label, value, icon: Icon }) => (
                <div key={label} className="card flex items-center gap-3 p-3.5">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    <Icon className="h-4 w-4" />
                  </span>
                  <div>
                    <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">{label}</p>
                    <p className="text-base font-bold">{value}</p>
                  </div>
                </div>
              ))}
            </section>
          )}

          {/* Syntax Errors */}
          {result.errors.length > 0 && (
            <section className="rounded-2xl border border-rose-300 bg-rose-50 p-4 text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100">
              <h2 className="mb-2 flex items-center gap-2 text-base font-bold">
                <AlertOctagon className="h-5 w-5 text-rose-600 dark:text-rose-400" />
                Syntax Errors ({result.errors.length})
              </h2>
              <ul className="space-y-1.5 text-sm">
                {result.errors.map((err, i) => (
                  <li key={i} className="font-mono text-xs sm:text-sm">{err}</li>
                ))}
              </ul>
            </section>
          )}

          {/* Issues & Recommendations + Index Hints */}
          {result.errors.length === 0 && (
            <div className="grid gap-4 lg:grid-cols-3">
              <section className="card p-4 lg:col-span-2">
                <h2 className="mb-3 flex items-center gap-2 text-base font-bold">
                  <AlertTriangle className="h-5 w-5 text-amber-500" />
                  Detected Issues &amp; Optimization Suggestions ({result.suggestions.length})
                </h2>
                {result.suggestions.length === 0 ? (
                  <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-200">
                    <CheckCircle2 className="h-4 w-4 shrink-0" />
                    No performance anti-patterns detected. Your query looks clean!
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {result.suggestions.map((s, idx) => (
                      <div
                        key={idx}
                        className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/50"
                      >
                        <div className="mb-1 flex flex-wrap items-center gap-2">
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase ${SEVERITY_STYLE[s.severity]}`}>
                            {s.severity}
                          </span>
                          <span className="text-sm font-semibold">{s.title}</span>
                        </div>
                        <p className="text-xs leading-relaxed text-slate-600 dark:text-slate-300">{s.description}</p>
                        <p className="mt-1.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-400">
                          Impact: {s.impact}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Index Recommendations */}
              <section className="card p-4">
                <h2 className="mb-3 flex items-center gap-2 text-base font-bold">
                  <KeyRound className="h-5 w-5 text-brand-500" />
                  Index Recommendations
                </h2>
                {result.index_recommendations.length === 0 ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    No additional index recommendations for this query.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {result.index_recommendations.map((idxSql, i) => (
                      <div
                        key={i}
                        className="rounded-xl border border-slate-200 bg-slate-50 p-2.5 font-mono text-xs text-slate-800 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200"
                      >
                        {idxSql}
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>
          )}

          {/* Optimized Query Output */}
          {result.errors.length === 0 && (
            <section className="card space-y-3 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                  <h2 className="text-base font-bold">Optimized MySQL Query</h2>
                  {result.is_optimized && (
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300">
                      Rewritten
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button className="btn btn-ghost !px-3 !py-1.5 text-xs" onClick={copyOptimized}>
                    {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                    Copy
                  </button>
                  {result.is_optimized && (
                    <button className="btn btn-ghost !px-3 !py-1.5 text-xs" onClick={applyOptimized}>
                      Apply to Editor
                    </button>
                  )}
                  <button
                    className="btn btn-primary !px-3 !py-1.5 text-xs"
                    onClick={() => onCompileMySQL(result.optimized_query)}
                  >
                    <Cpu className="h-3.5 w-3.5" />
                    Inspect in MySQL Compiler
                  </button>
                </div>
              </div>

              <SqlEditor label="Optimized MySQL query" value={result.optimized_query} readOnly rows={5} />

              {result.is_optimized && (
                <div className="rounded-xl border border-slate-200 dark:border-slate-800">
                  <button
                    onClick={() => setShowDiff((v) => !v)}
                    className="flex w-full items-center justify-between px-3.5 py-2.5 text-left text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800/50"
                  >
                    <span>Before vs. After Optimization Summary</span>
                    {showDiff ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                  </button>
                  {showDiff && (
                    <div className="grid gap-3 border-t border-slate-200 p-3.5 md:grid-cols-2 dark:border-slate-800">
                      <div>
                        <p className="mb-1 text-[11px] font-semibold uppercase text-rose-600 dark:text-rose-400">
                          Original Query
                        </p>
                        <pre className="overflow-x-auto rounded-lg bg-rose-50/70 p-2.5 font-mono text-xs text-slate-800 dark:bg-rose-950/30 dark:text-slate-200">
                          {query.trim()}
                        </pre>
                      </div>
                      <div>
                        <p className="mb-1 text-[11px] font-semibold uppercase text-emerald-600 dark:text-emerald-400">
                          Optimized Query
                        </p>
                        <pre className="overflow-x-auto rounded-lg bg-emerald-50/70 p-2.5 font-mono text-xs text-slate-800 dark:bg-emerald-950/30 dark:text-slate-200">
                          {result.optimized_query}
                        </pre>
                      </div>
                    </div>
                  )}
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  );
}
