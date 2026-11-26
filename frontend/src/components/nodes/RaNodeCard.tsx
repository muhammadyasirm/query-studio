import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import type { RaNode } from "../../types/api";

export type RaCardData = { node: RaNode; selected: boolean };
export type RaFlowNode = Node<RaCardData, "ra">;

const TONES: Record<string, string> = {
  relation: "border-emerald-400 bg-emerald-50 text-emerald-900 dark:border-emerald-600 dark:bg-emerald-950 dark:text-emerald-100",
  rename: "border-teal-400 bg-teal-50 text-teal-900 dark:border-teal-600 dark:bg-teal-950 dark:text-teal-100",
  selection: "border-violet-400 bg-violet-50 text-violet-900 dark:border-violet-600 dark:bg-violet-950 dark:text-violet-100",
  projection: "border-sky-400 bg-sky-50 text-sky-900 dark:border-sky-600 dark:bg-sky-950 dark:text-sky-100",
  join: "border-rose-400 bg-rose-50 text-rose-900 dark:border-rose-600 dark:bg-rose-950 dark:text-rose-100",
  cross_join: "border-rose-400 bg-rose-50 text-rose-900 dark:border-rose-600 dark:bg-rose-950 dark:text-rose-100",
  aggregation: "border-amber-400 bg-amber-50 text-amber-900 dark:border-amber-600 dark:bg-amber-950 dark:text-amber-100",
};
const DEFAULT_TONE = "border-indigo-400 bg-indigo-50 text-indigo-900 dark:border-indigo-500 dark:bg-indigo-950 dark:text-indigo-100";
const MAX_LINES = 3;

export const RA_NODE_SIZE = { width: 230, height: 104 };

export function RaNodeCard({ data }: NodeProps<RaFlowNode>) {
  const { node, selected } = data;
  const shown = node.args.slice(0, MAX_LINES);
  return (
    <div style={RA_NODE_SIZE}
      className={`flex items-center gap-3 rounded-xl border-2 px-3 text-xs shadow-sm ${TONES[node.operator] ?? DEFAULT_TONE} ${selected ? "outline outline-2 outline-offset-2 outline-brand-500" : ""}`}>
      <Handle type="target" position={Position.Top} className="!h-2 !w-2 !bg-slate-400" />
      <span className="w-9 shrink-0 text-center text-3xl font-semibold" aria-hidden="true">{node.symbol}</span>
      <div className="min-w-0 flex-1">
        <div className="font-semibold capitalize">{node.operator.replace("_", " ")}</div>
        {shown.map((a, i) => <div key={i} className="truncate font-mono opacity-90" title={a}>{a}</div>)}
        {node.args.length > MAX_LINES && <div className="opacity-60">+{node.args.length - MAX_LINES} more</div>}
      </div>
      <Handle type="source" position={Position.Bottom} className="!h-2 !w-2 !bg-slate-400" />
    </div>
  );
}
