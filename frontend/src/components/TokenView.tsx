import { CATEGORY_STYLES } from "../constants";
import type { Token, TokenCategory } from "../types/api";

const MAX_ROWS = 1000;

export function TokenView({ tokens }: { tokens: Token[] }) {
  const categories = Object.keys(CATEGORY_STYLES) as TokenCategory[];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 text-xs" aria-label="Legend">
        {categories.map((c) => (
          <span key={c} className={`rounded-full px-2 py-0.5 ${CATEGORY_STYLES[c].chip}`}>{CATEGORY_STYLES[c].label}</span>
        ))}
        <span className="ml-auto text-slate-500">{tokens.length} tokens</span>
      </div>
      <div className="flex flex-wrap gap-1.5 rounded-xl bg-slate-100 p-3 font-mono text-sm dark:bg-slate-800/60">
        {tokens.map((t, i) => (
          <span key={i} tabIndex={0}
            title={`${t.type} · ${t.category} · line ${t.line}, col ${t.column}`}
            className={`rounded px-1.5 py-0.5 ${CATEGORY_STYLES[t.category].chip}`}>{t.value}</span>
        ))}
      </div>
      <div className="max-h-96 overflow-auto rounded-xl border border-slate-200 dark:border-slate-700">
        <table className="w-full text-left text-sm">
          <thead className="sticky top-0 bg-slate-100 text-xs uppercase text-slate-500 dark:bg-slate-800">
            <tr><th className="p-2">#</th><th className="p-2">Line:Col</th><th className="p-2">Type</th><th className="p-2">Category</th><th className="p-2">Value</th></tr>
          </thead>
          <tbody>
            {tokens.slice(0, MAX_ROWS).map((t, i) => (
              <tr key={i} className="border-t border-slate-100 dark:border-slate-800">
                <td className="p-2 text-slate-400">{i + 1}</td>
                <td className="p-2 font-mono text-xs">{t.line}:{t.column}</td>
                <td className="p-2 font-mono text-xs">{t.type}</td>
                <td className="p-2"><span className={`rounded-full px-2 py-0.5 text-xs ${CATEGORY_STYLES[t.category].chip}`}>{t.category}</span></td>
                <td className="p-2 font-mono">{t.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {tokens.length > MAX_ROWS && <p className="p-2 text-xs text-slate-500">Showing the first {MAX_ROWS} tokens.</p>}
      </div>
    </div>
  );
}
