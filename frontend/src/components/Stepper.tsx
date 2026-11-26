import { CheckCircle2, Circle, XCircle } from "lucide-react";
import { STEPS } from "../constants";
import type { StageKey, StageState } from "../types/api";

interface Props {
  statuses: Partial<Record<StageKey, StageState>>;
  active: number;
  enabled: (index: number) => boolean;
  onSelect: (index: number) => void;
}

export function Stepper({ statuses, active, enabled, onSelect }: Props) {
  return (
    <ol className="flex items-stretch gap-1 overflow-x-auto" aria-label="Compilation stages">
      {STEPS.map((step, i) => {
        const status = statuses[step.key];
        const isActive = i === active;
        const ok = enabled(i);
        let icon = <Circle className="h-5 w-5 text-slate-400" />;
        let tone = "border-slate-200 dark:border-slate-700";
        if (status === "error") { icon = <XCircle className="h-5 w-5 text-rose-500" />; tone = "border-rose-400 bg-rose-50 dark:bg-rose-950/40"; }
        else if (isActive) { icon = <Circle className="h-5 w-5 fill-brand-500 text-brand-500" />; tone = "border-brand-500 bg-brand-50 dark:bg-brand-600/10"; }
        else if (status === "success") { icon = <CheckCircle2 className="h-5 w-5 text-emerald-500" />; tone = "border-emerald-300 dark:border-emerald-700"; }
        return (
          <li key={step.key} className="min-w-[8.5rem] flex-1">
            <button disabled={!ok} onClick={() => onSelect(i)} aria-current={isActive ? "step" : undefined}
              className={`flex h-full w-full items-center gap-2 rounded-xl border p-2.5 text-left text-sm transition ${tone} ${ok ? "hover:shadow" : "cursor-not-allowed opacity-50"} ${isActive && status === "error" ? "ring-2 ring-rose-400" : isActive ? "ring-2 ring-brand-500/40" : ""}`}>
              {icon}
              <span><span className="block text-[11px] uppercase tracking-wide text-slate-500">Step {i + 1}</span>
                <span className="font-medium">{step.title}</span></span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
