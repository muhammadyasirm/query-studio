import { useState } from "react";
import { ChevronDown, ChevronRight, Key, Link2 } from "lucide-react";
import type { SchemaDef } from "../types/api";

interface Props {
  schema: SchemaDef | null;
  usedTables?: string[];
  customSchema: string;
  onCustomSchemaChange: (value: string) => void;
}

export function SchemaViewer({ schema, usedTables = [], customSchema, onCustomSchemaChange }: Props) {
  const [open, setOpen] = useState(false);
  const used = new Set(usedTables.map((t) => t.toLowerCase()));
  return (
    <section className="card">
      <button className="flex w-full items-center gap-2 p-3 text-left text-sm font-semibold" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        Schema / catalog {schema && <span className="font-normal text-slate-500">({schema.tables.length} sample tables)</span>}
      </button>
      {open && (
        <div className="space-y-3 border-t border-slate-200 p-3 dark:border-slate-800">
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {schema?.tables.map((t) => (
              <div key={t.name} className={`rounded-xl border p-2 text-xs ${used.has(t.name.toLowerCase()) ? "border-brand-500 bg-brand-50 dark:bg-brand-600/10" : "border-slate-200 dark:border-slate-700"}`}>
                <p className="mb-1 font-semibold">{t.name}</p>
                <ul className="space-y-0.5">
                  {t.columns.map((c) => (
                    <li key={c.name} className="flex items-center gap-1 font-mono">
                      {c.primary_key ? <Key className="h-3 w-3 text-amber-500" aria-label="primary key" /> : c.foreign_key ? <Link2 className="h-3 w-3 text-sky-500" aria-label="foreign key" /> : <span className="w-3" />}
                      <span>{c.name}</span><span className="ml-auto text-slate-400" title={c.foreign_key ?? undefined}>{c.data_type}</span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
          <label className="block text-xs font-medium">
            Custom schema (optional): CREATE TABLE statements or JSON {"{ \"tables\": [...] }"}. Leave empty to use the sample catalog.
            <textarea value={customSchema} onChange={(e) => onCustomSchemaChange(e.target.value)} rows={4} spellCheck={false}
              className="mt-1 w-full rounded-xl border border-slate-200 bg-white p-2 font-mono text-xs dark:border-slate-700 dark:bg-slate-900"
              placeholder="CREATE TABLE pets (id INT PRIMARY KEY, name VARCHAR(50));" />
          </label>
        </div>
      )}
    </section>
  );
}
