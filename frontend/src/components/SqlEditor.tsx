import { useMemo, useRef } from "react";
import { highlightSql } from "../utils/highlight";

interface Props {
  value: string;
  onChange?: (value: string) => void;
  onSubmit?: () => void;
  readOnly?: boolean;
  label: string;
  rows?: number;
  placeholder?: string;
}

const TEXT = "font-mono text-sm leading-6 p-3 whitespace-pre-wrap break-words";

/** Textarea with a syntax-highlighted overlay (no heavy editor dependency). */
export function SqlEditor({ value, onChange, onSubmit, readOnly, label, rows = 9, placeholder }: Props) {
  const preRef = useRef<HTMLPreElement>(null);
  const segments = useMemo(() => highlightSql(value), [value]);
  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-white focus-within:ring-2 focus-within:ring-brand-500 dark:border-slate-700 dark:bg-slate-900">
      <pre ref={preRef} aria-hidden="true" className={`pointer-events-none absolute inset-0 m-0 overflow-hidden ${TEXT}`}>
        {segments.map((s, i) => <span key={i} className={s.cls}>{s.text}</span>)}{"\n"}
      </pre>
      <textarea
        aria-label={label} value={value} rows={rows} readOnly={readOnly} spellCheck={false}
        placeholder={placeholder}
        onChange={(e) => onChange?.(e.target.value)}
        onScroll={(e) => { if (preRef.current) preRef.current.scrollTop = e.currentTarget.scrollTop; }}
        onKeyDown={(e) => {
          if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); onSubmit?.(); }
        }}
        className={`relative block w-full resize-y overflow-auto bg-transparent text-transparent caret-slate-900 outline-none dark:caret-white ${TEXT}`}
      />
    </div>
  );
}
