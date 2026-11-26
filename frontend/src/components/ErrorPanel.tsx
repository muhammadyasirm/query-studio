import { AlertOctagon, Lightbulb } from "lucide-react";
import type { ErrorDetail } from "../types/api";
import { lineAt } from "../utils/tree";

export function ErrorPanel({ error, sql }: { error: ErrorDetail; sql: string }) {
  const snippet = lineAt(sql, error.line);
  return (
    <div className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100" role="alert">
      <div className="flex items-start gap-2">
        <AlertOctagon className="mt-0.5 h-5 w-5 shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="font-semibold">{error.message}</p>
          {error.line !== null && (
            <p className="text-sm opacity-80">Line {error.line}{error.column !== null ? `, column ${error.column}` : ""}</p>
          )}
          {snippet !== null && (
            <pre className="mt-2 overflow-x-auto rounded-lg bg-white/70 p-2 font-mono text-xs dark:bg-black/30">{snippet}
{error.column ? " ".repeat(Math.max(0, error.column - 1)) + "^" : ""}</pre>
          )}
          {error.hint && (
            <p className="mt-2 flex items-start gap-1.5 text-sm"><Lightbulb className="mt-0.5 h-4 w-4 shrink-0" />{error.hint}</p>
          )}
        </div>
      </div>
    </div>
  );
}
