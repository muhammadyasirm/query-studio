import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Eraser, Pause, Play, PlayCircle } from "lucide-react";
import { api, ApiError } from "../api/client";
import { COMPILER_EXAMPLES, DIALECTS, MONGODB_EXAMPLES, STEPS, dialectLabel } from "../constants";
import type { CompileResponse, Dialect, ErrorDetail, SchemaDef, SchemaInput } from "../types/api";
import { SqlEditor } from "../components/SqlEditor";
import { Stepper } from "../components/Stepper";
import { TokenView } from "../components/TokenView";
import { AstGraph } from "../components/AstGraph";
import { RaGraph } from "../components/RaGraph";
import { SemanticPanel } from "../components/SemanticPanel";
import { SchemaViewer } from "../components/SchemaViewer";
import { ErrorPanel } from "../components/ErrorPanel";
import { Spinner } from "../components/Spinner";
import { useToast } from "../components/ToastProvider";
import type { Theme } from "../hooks/useTheme";

const AUTOPLAY_MS = 1600;

/** Turn the custom-schema textarea into the API's SchemaInput. */
function buildSchema(text: string): SchemaInput | undefined {
  const t = text.trim();
  if (!t) return undefined;
  if (t.startsWith("{")) {
    try {
      const parsed = JSON.parse(t) as SchemaInput;
      if (Array.isArray(parsed.tables)) return { tables: parsed.tables };
    } catch { /* fall through to CREATE TABLE */ }
  }
  return { create_sql: t };
}

interface Props {
  theme: Theme;
  dialect: Dialect;
  onDialectChange: (d: Dialect) => void;
  externalQuery?: { sql: string; nonce: number } | null;
}

export function CompilerPage({ theme, dialect, onDialectChange, externalQuery }: Props) {
  const toast = useToast();
  const examples = dialect === "mysql" ? COMPILER_EXAMPLES : MONGODB_EXAMPLES;
  const [sql, setSql] = useState(() =>
    dialect === "mysql" ? COMPILER_EXAMPLES[0].sql : MONGODB_EXAMPLES[0].sql
  );
  const [result, setResult] = useState<CompileResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [schema, setSchema] = useState<SchemaDef | null>(null);
  const [customSchema, setCustomSchema] = useState("");

  useEffect(() => {
    api.defaultSchema().then(setSchema).catch((e) =>
      toast("error", e instanceof ApiError ? e.detail.message : "Could not load the sample schema."));
  }, [toast]);

  // Sync query when launched from Optimizer or Converter, or when dialect switches between pages
  useEffect(() => {
    if (externalQuery) {
      setSql(externalQuery.sql);
      setResult(null);
      setActive(0);
      setSelectedNodeId(null);
    }
  }, [externalQuery]);

  const switchDialect = (next: Dialect) => {
    if (next === dialect) return;
    onDialectChange(next);
    setSql(next === "mysql" ? COMPILER_EXAMPLES[0].sql : MONGODB_EXAMPLES[0].sql);
    setResult(null);
    setActive(0);
    setPlaying(false);
    setSelectedNodeId(null);
  };

  const enabled = useCallback((i: number) =>
    i === 0 || (result !== null && result.stage_status[STEPS[i].key] !== "skipped"), [result]);
  const nextEnabled = useCallback((from: number): number | null => {
    for (let i = from + 1; i < STEPS.length; i++) if (enabled(i)) return i;
    return null;
  }, [enabled]);

  useEffect(() => {
    if (!playing) return;
    if (nextEnabled(active) === null) { setPlaying(false); return; }
    const id = window.setTimeout(() => {
      const n = nextEnabled(active);
      if (n !== null) setActive(n);
    }, AUTOPLAY_MS);
    return () => window.clearTimeout(id);
  }, [playing, active, nextEnabled]);

  const compile = async () => {
    if (!sql.trim()) { toast("error", "Enter a query first."); return; }
    setLoading(true); setPlaying(false); setSelectedNodeId(null);
    try {
      const res = await api.compile({ sql, dialect, schema: buildSchema(customSchema) });
      setResult(res);
      const failed = STEPS.findIndex((s) => res.stage_status[s.key] === "error");
      setActive(failed >= 0 ? failed : 1);
      if (failed >= 0) toast("error", `${STEPS[failed].title} failed.`);
      else toast("success", `${dialectLabel(dialect)} query compiled successfully.`);
    } catch (e) {
      toast("error", e instanceof ApiError ? `${e.detail.message}${e.detail.hint ? " " + e.detail.hint : ""}` : "Compilation failed.");
    } finally { setLoading(false); }
  };

  const clear = () => { setSql(""); setResult(null); setActive(0); setPlaying(false); setSelectedNodeId(null); };
  const startAutoPlay = () => { if (!result) return; setActive(0); setPlaying(true); };
  const highlightIds = useMemo(() => {
    const ids = [...(result?.semantic?.errors ?? []), ...(result?.semantic?.warnings ?? [])]
      .map((c) => c.node_id).filter((x): x is string => !!x);
    return selectedNodeId ? [...ids, selectedNodeId] : ids;
  }, [result, selectedNodeId]);

  const dark = theme === "dark";
  const key = STEPS[active].key;
  const stageError = (stage: string): ErrorDetail | undefined => result?.errors.find((e) => e.stage === stage);

  const panel = () => {
    if (key === "sql_input") {
      const info = result?.sql_input;
      const stats: [string, string][] = [
        ["Length", `${info?.length ?? sql.length} chars`],
        ["Lines", String(info?.line_count ?? (sql ? sql.split("\n").length : 0))],
        ["Engine", dialectLabel(info?.dialect ?? dialect)],
      ];
      return (
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-3">{stats.map(([k, v]) => (
            <div key={k} className="rounded-xl bg-slate-100 p-3 dark:bg-slate-800"><p className="text-xs uppercase text-slate-500">{k}</p><p className="font-semibold">{v}</p></div>))}</div>
          <SqlEditor label="Formatted query" value={info?.sql ?? sql} readOnly rows={Math.min(14, (info?.line_count ?? 4) + 1)} />
          <p className="text-sm text-slate-500">
            The raw {dialectLabel(dialect)} query text is passed to the lexer, which splits it into categorized tokens.
          </p>
        </div>
      );
    }
    if (!result) return null;
    const err = stageError(key);
    if (key === "lexical") return result.tokens ? <TokenView tokens={result.tokens} /> : err && <ErrorPanel error={err} sql={sql} />;
    if (key === "syntax") return result.ast
      ? <AstGraph key={`${result.sql_input.sql}|${dialect}`} ast={result.ast} highlightIds={highlightIds}
          selectedId={selectedNodeId} onSelect={setSelectedNodeId} dark={dark} />
      : err && <ErrorPanel error={err} sql={sql} />;
    if (key === "semantic") return result.semantic ? (
      <SemanticPanel semantic={result.semantic} ast={result.ast} selectedNodeId={selectedNodeId}
        onSelectNode={setSelectedNodeId} onShowInAst={() => setActive(2)} schema={schema}
        customSchema={customSchema} onCustomSchemaChange={setCustomSchema} />
    ) : err && <ErrorPanel error={err} sql={sql} />;
    return result.relational_algebra ? <RaGraph result={result.relational_algebra} dark={dark} />
      : err && <ErrorPanel error={err} sql={sql} />;
  };

  return (
    <div className="space-y-4">
      <section className="card space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-200 p-0.5 dark:border-slate-700" role="group" aria-label="Engine">
            {DIALECTS.map((d) => (
              <button key={d.value} aria-pressed={dialect === d.value}
                onClick={() => switchDialect(d.value)}
                className={`btn !py-1.5 ${dialect === d.value ? "btn-primary" : "text-slate-600 dark:text-slate-300"}`}>{d.label}</button>
            ))}
          </div>
          <select aria-label="Example queries" value="" className="btn btn-ghost"
            onChange={(e) => { const ex = examples[Number(e.target.value)]; if (ex) { setSql(ex.sql); setResult(null); setActive(0); } }}>
            <option value="" disabled>{dialectLabel(dialect)} examples…</option>
            {["Valid", "Errors"].map((g) => (
              <optgroup key={g} label={g === "Valid" ? "Valid queries" : "Intentional errors"}>
                {examples.map((ex, i) => ex.group === g ? <option key={ex.label} value={i}>{ex.label}</option> : null)}
              </optgroup>))}
          </select>
          <button className="btn btn-ghost ml-auto" onClick={clear}><Eraser className="h-4 w-4" />Clear</button>
          <button className="btn btn-primary" onClick={compile} disabled={loading}>
            {loading ? <Spinner /> : <Play className="h-4 w-4" />}Compile {dialectLabel(dialect)} <kbd className="hidden text-[10px] opacity-70 sm:inline">Ctrl+Enter</kbd></button>
        </div>
        <SqlEditor
          label={`${dialectLabel(dialect)} query`}
          value={sql}
          onChange={setSql}
          onSubmit={compile}
          placeholder={dialect === "mysql" ? "SELECT * FROM students;" : "db.students.find({ age: { $gt: 18 } })"}
        />
      </section>

      <Stepper statuses={result ? { ...result.stage_status } : {}} active={active} enabled={enabled} onSelect={(i) => { setPlaying(false); setActive(i); }} />

      <section className="card p-4" aria-live="polite">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h2 className="mr-auto text-lg font-semibold">Step {active + 1}: {STEPS[active].title}</h2>
          <button className="btn btn-ghost" disabled={active === 0} onClick={() => { setPlaying(false); setActive(active - 1); }}><ChevronLeft className="h-4 w-4" />Previous</button>
          <button className="btn btn-ghost" disabled={nextEnabled(active) === null} onClick={() => { setPlaying(false); const n = nextEnabled(active); if (n !== null) setActive(n); }}>Next<ChevronRight className="h-4 w-4" /></button>
          <button className="btn btn-ghost" disabled={!result} onClick={() => (playing ? setPlaying(false) : startAutoPlay())}>
            {playing ? <Pause className="h-4 w-4" /> : <PlayCircle className="h-4 w-4" />}{playing ? "Pause" : "Auto-play"}</button>
        </div>
        {!result && active !== 0 ? <p className="text-slate-500">Compile a query to see this step.</p> : panel()}
        {result && result.semantic && key === "semantic" && result.stage_status.semantic === "error" && stageError("semantic") && (
          <div className="mt-3"><ErrorPanel error={stageError("semantic") as ErrorDetail} sql={sql} /></div>)}
      </section>

      {key !== "semantic" && <SchemaViewer schema={schema} customSchema={customSchema} onCustomSchemaChange={setCustomSchema}
        usedTables={result?.semantic?.resolved_columns.map((r) => r.table) ?? []} />}
    </div>
  );
}
