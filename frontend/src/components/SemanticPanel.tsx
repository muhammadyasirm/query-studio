import { useState } from "react";
import { AlertTriangle, CheckCircle2, Crosshair, XCircle } from "lucide-react";
import type { AstNode, SchemaDef, SemanticCheck, SemanticResult } from "../types/api";
import { findNode } from "../utils/tree";
import { SchemaViewer } from "./SchemaViewer";

type Filter = "all" | "fail" | "warn" | "pass";

interface Props {
  semantic: SemanticResult;
  ast: AstNode | null;
  selectedNodeId: string | null;
  onSelectNode: (id: string | null) => void;
  onShowInAst: () => void;
  schema: SchemaDef | null;
  customSchema: string;
  onCustomSchemaChange: (v: string) => void;
}

const ICON = {
  pass: <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" aria-label="pass" />,
  fail: <XCircle className="h-4 w-4 shrink-0 text-rose-500" aria-label="fail" />,
  warn: <AlertTriangle className="h-4 w-4 shrink-0 text-amber-500" aria-label="warning" />,
};

export function SemanticPanel(p: Props) {
  const [filter, setFilter] = useState<Filter>("all");
  const counts = { all: p.semantic.checks.length, fail: p.semantic.errors.length,
                   warn: p.semantic.warnings.length,
                   pass: p.semantic.checks.filter((c) => c.status === "pass").length };
  const shown: SemanticCheck[] = p.semantic.checks.filter((c) => filter === "all" || c.status === filter);
  const node = findNode(p.ast, p.selectedNodeId);
  const tables = [...new Set(p.semantic.resolved_columns.map((r) => r.table))];
  return (
    <div className="space-y-4">
      <div className={`rounded-xl border p-3 text-sm font-medium ${p.semantic.valid
        ? "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100"
        : "border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"}`}>
        {p.semantic.valid ? "Query is semantically valid." : `${counts.fail} semantic error(s) found.`}
        {counts.warn > 0 && ` ${counts.warn} warning(s).`}
      </div>
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter checks">
        {(["all", "fail", "warn", "pass"] as Filter[]).map((f) => (
          <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
            className={`btn !py-1 text-xs ${filter === f ? "btn-primary" : "btn-ghost"}`}>{f} ({counts[f]})</button>
        ))}
      </div>
      <div className="grid gap-3 lg:grid-cols-[1fr_18rem]">
        <ul className="card max-h-[26rem] divide-y divide-slate-100 overflow-auto dark:divide-slate-800">
          {shown.map((c, i) => (
            <li key={i}>
              <button disabled={!c.node_id} onClick={() => p.onSelectNode(c.node_id ?? null)}
                className={`flex w-full items-start gap-2 p-2.5 text-left text-sm ${c.node_id ? "hover:bg-slate-50 dark:hover:bg-slate-800/60" : "cursor-default"} ${c.node_id && c.node_id === p.selectedNodeId ? "bg-brand-50 dark:bg-brand-600/10" : ""}`}>
                {ICON[c.status]}<span className="flex-1 break-words">{c.message}</span>
                {c.node_id && <Crosshair className="mt-0.5 h-3.5 w-3.5 shrink-0 text-slate-400" aria-label="linked to AST node" />}
              </button>
            </li>
          ))}
          {shown.length === 0 && <li className="p-3 text-sm text-slate-500">No checks in this category.</li>}
        </ul>
        <aside className="card p-3 text-sm">
          <h3 className="mb-2 font-semibold">Linked AST node</h3>
          {node ? (
            <div className="space-y-1">
              <p className="font-mono text-xs">{node.id} · {node.node_type}</p>
              <p className="font-semibold">{node.label}</p>
              {node.value && <p className="break-words font-mono text-xs">{node.value}</p>}
              <button className="btn btn-ghost mt-2 !py-1 text-xs" onClick={p.onShowInAst}>Show in syntax tree</button>
            </div>
          ) : <p className="text-slate-500">Click a check to locate its AST node. Failed and warned nodes are ringed in red in the syntax tree.</p>}
        </aside>
      </div>
      {p.semantic.resolved_columns.length > 0 && (
        <details className="card p-3 text-sm">
          <summary className="cursor-pointer font-semibold">Resolved columns ({p.semantic.resolved_columns.length})</summary>
          <table className="mt-2 w-full text-left text-xs">
            <thead className="text-slate-500"><tr><th className="p-1">Column</th><th className="p-1">Table</th><th className="p-1">Type</th></tr></thead>
            <tbody>{p.semantic.resolved_columns.map((r, i) => (
              <tr key={i} className="border-t border-slate-100 font-mono dark:border-slate-800">
                <td className="p-1">{r.column}</td><td className="p-1">{r.table}</td><td className="p-1">{r.data_type}</td></tr>))}</tbody>
          </table>
        </details>
      )}
      <SchemaViewer schema={p.schema} usedTables={tables} customSchema={p.customSchema} onCustomSchemaChange={p.onCustomSchemaChange} />
    </div>
  );
}
