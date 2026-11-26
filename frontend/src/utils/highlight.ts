import { MQL_KEYWORDS, SQL_KEYWORDS } from "../constants";

export interface Segment { text: string; cls: string }

const RE =
  /(--[^\n]*|\/\/[^\n]*|\/\*[\s\S]*?(?:\*\/|$))|('(?:[^'\\]|\\.|'')*'?)|("(?:[^"\\]|\\.)*"?|`[^`]*`?)|(\$[A-Za-z_][A-Za-z0-9_]*)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|(\s+)|([\s\S])/g;

/** Splits SQL or MongoDB MQL into coloured segments for the editor overlay. */
export function highlightSql(query: string): Segment[] {
  const out: Segment[] = [];
  for (const m of query.matchAll(RE)) {
    const text = m[0];
    let cls = "";
    if (m[1]) cls = "text-slate-400 italic";
    else if (m[2]) cls = "text-emerald-600 dark:text-emerald-400";
    else if (m[3]) cls = "text-violet-600 dark:text-violet-400";
    else if (m[4]) cls = "text-rose-600 font-semibold dark:text-rose-400";
    else if (m[5]) cls = "text-amber-600 dark:text-amber-400";
    else if (m[6]) {
      const rest = query.slice((m.index ?? 0) + text.length);
      if (SQL_KEYWORDS.has(text.toUpperCase()) || MQL_KEYWORDS.has(text)) {
        cls = "text-blue-600 font-semibold dark:text-blue-400";
      } else if (/^\s*\(/.test(rest)) {
        cls = "text-cyan-600 dark:text-cyan-400";
      }
    }
    out.push({ text, cls });
  }
  return out;
}
