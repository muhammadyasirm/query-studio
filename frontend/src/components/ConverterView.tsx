import { useState } from "react";
import { AlertTriangle, ArrowLeftRight, ArrowRight, Check, Copy, Cpu, ListChecks, Play } from "lucide-react";
import { CONVERTER_EXAMPLES, dialectLabel } from "../constants";
import { api, ApiError } from "../api/client";
import type { Dialect, TranspileResponse } from "../types/api";
import { copyText } from "../utils/clipboard";
import { SqlEditor } from "./SqlEditor";
import { Spinner } from "./Spinner";
import { useToast } from "./ToastProvider";

const other = (d: Dialect): Dialect => (d === "mysql" ? "mongodb" : "mysql");

interface Props {
  onCompileQuery?: (dialect: Dialect, query: string) => void;
}

export function ConverterView({ onCompileQuery }: Props) {
  const toast = useToast();
  const [source, setSource] = useState<Dialect>("mysql");
  const [sql, setSql] = useState(CONVERTER_EXAMPLES.mysql[0].sql);
  const [result, setResult] = useState<TranspileResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const target = other(source);

  const convert = async () => {
    if (!sql.trim()) { toast("error", "Enter a query to convert."); return; }
    setLoading(true);
    try {
      setResult(await api.transpile({ sql, source_dialect: source, target_dialect: target }));
      toast("success", `Converted ${dialectLabel(source)} → ${dialectLabel(target)}`);
    } catch (e) {
      setResult(null);
      toast("error", e instanceof ApiError ? `${e.detail.message}${e.detail.hint ? " " + e.detail.hint : ""}` : "Conversion failed.");
    } finally { setLoading(false); }
  };

  const swap = () => {
    if (result) setSql(result.converted);
    setSource(target);
    setResult(null);
  };
  const pickMode = (d: Dialect) => {
    if (d !== source) {
      setSource(d);
      setResult(null);
      setSql(CONVERTER_EXAMPLES[d][0].sql);
    }
  };
  const copy = async () => {
    if (!result) return;
    const ok = await copyText(result.converted);
    setCopied(ok); toast(ok ? "success" : "error", ok ? "Converted query copied" : "Copy failed");
    window.setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div className="space-y-4">
      <div className="card flex flex-wrap items-center gap-2 p-4">
        {(["mysql", "mongodb"] as Dialect[]).map((d) => (
          <button key={d} onClick={() => pickMode(d)} aria-pressed={source === d}
            className={`btn ${source === d ? "btn-primary" : "btn-ghost"}`}>
            {dialectLabel(d)} <ArrowRight className="h-4 w-4" /> {dialectLabel(other(d))}</button>
        ))}
        <button className="btn btn-ghost" onClick={swap} aria-label="Swap source and target">
          <ArrowLeftRight className="h-4 w-4" />Swap
        </button>
        <select aria-label="Example queries" className="btn btn-ghost" value=""
          onChange={(e) => { const ex = CONVERTER_EXAMPLES[source][Number(e.target.value)]; if (ex) { setSql(ex.sql); setResult(null); } }}>
          <option value="" disabled>{dialectLabel(source)} examples…</option>
          {CONVERTER_EXAMPLES[source].map((ex, i) => <option key={ex.label} value={i}>{ex.label}</option>)}
        </select>
        <button className="btn btn-primary ml-auto" onClick={convert} disabled={loading}>
          {loading ? <Spinner /> : <Play className="h-4 w-4" />}Convert <kbd className="hidden text-[10px] opacity-70 sm:inline">Ctrl+Enter</kbd>
        </button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="card p-4">
          <h2 className="mb-2 text-sm font-semibold">{dialectLabel(source)} (Source)</h2>
          <SqlEditor label="Source query" value={sql} onChange={setSql} onSubmit={convert} rows={12} />
        </section>
        <section className="card p-4">
          <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">{dialectLabel(target)} (Converted Result)</h2>
            <div className="flex items-center gap-1.5">
              <button className="btn btn-ghost !px-2.5 !py-1 text-xs" onClick={copy} disabled={!result}>
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}Copy
              </button>
              {onCompileQuery && result && (
                <button
                  className="btn btn-primary !px-2.5 !py-1 text-xs"
                  onClick={() => onCompileQuery(target, result.converted)}
                >
                  <Cpu className="h-3.5 w-3.5" />Compile {dialectLabel(target)}
                </button>
              )}
            </div>
          </div>
          <SqlEditor label="Converted query" value={result?.converted ?? ""} readOnly rows={12}
            placeholder={`Converted ${dialectLabel(target)} query appears here…`} />
        </section>
      </div>

      {result && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className="card p-4">
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
              <ListChecks className="h-4 w-4 text-emerald-500" />Transformations applied
            </h3>
            <ul className="list-disc space-y-1 pl-5 text-sm">{result.changes.map((c, i) => <li key={i}>{c}</li>)}</ul>
          </section>
          <section className="card p-4">
            <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
              <AlertTriangle className="h-4 w-4 text-amber-500" />Warnings &amp; Compatibility Notes
            </h3>
            {result.warnings.length
              ? <ul className="list-disc space-y-1 pl-5 text-sm">{result.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
              : <p className="text-sm text-slate-500">No warnings: the conversion looks clean and exact.</p>}
          </section>
        </div>
      )}
    </div>
  );
}
