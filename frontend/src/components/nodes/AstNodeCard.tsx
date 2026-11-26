import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { Minus, Plus } from "lucide-react";
import type { AstNode } from "../../types/api";

export type AstCardData = {
  node: AstNode;
  hasChildren: boolean;
  collapsed: boolean;
  highlighted: boolean;
  selected: boolean;
  onToggle: (id: string) => void;
};
export type AstFlowNode = Node<AstCardData, "ast">;

/** Colour by node type (full class strings so Tailwind keeps them). */
export function astTone(nodeType: string): string {
  if (["Select", "Union", "Intersect", "Except", "Subquery", "With", "CTE"].includes(nodeType))
    return "border-indigo-400 bg-indigo-50 text-indigo-900 dark:border-indigo-500 dark:bg-indigo-950 dark:text-indigo-100";
  if (["Table", "From", "Projections"].includes(nodeType))
    return "border-emerald-400 bg-emerald-50 text-emerald-900 dark:border-emerald-600 dark:bg-emerald-950 dark:text-emerald-100";
  if (["Column", "Identifier", "Star", "Alias", "TableAlias"].includes(nodeType))
    return "border-sky-400 bg-sky-50 text-sky-900 dark:border-sky-600 dark:bg-sky-950 dark:text-sky-100";
  if (["Literal", "Boolean", "Null"].includes(nodeType))
    return "border-amber-400 bg-amber-50 text-amber-900 dark:border-amber-600 dark:bg-amber-950 dark:text-amber-100";
  if (["Where", "Having", "Group", "Order", "Ordered", "Limit", "Offset", "Distinct"].includes(nodeType))
    return "border-violet-400 bg-violet-50 text-violet-900 dark:border-violet-600 dark:bg-violet-950 dark:text-violet-100";
  if (nodeType === "Join")
    return "border-rose-400 bg-rose-50 text-rose-900 dark:border-rose-600 dark:bg-rose-950 dark:text-rose-100";
  return "border-slate-300 bg-white text-slate-800 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100";
}

export function AstNodeCard({ data }: NodeProps<AstFlowNode>) {
  const { node, hasChildren, collapsed, highlighted, selected, onToggle } = data;
  return (
    <div style={{ width: 190, height: 64 }}
      className={`relative flex flex-col justify-center rounded-xl border-2 px-3 py-1 text-xs shadow-sm ${astTone(node.node_type)} ${highlighted ? "ring-4 ring-rose-500/70" : ""} ${selected ? "outline outline-2 outline-offset-2 outline-brand-500" : ""}`}>
      <Handle type="target" position={Position.Top} className="!h-2 !w-2 !bg-slate-400" />
      <div className="truncate font-semibold">{node.label}</div>
      {node.value ? <div className="truncate font-mono opacity-80" title={node.value}>{node.value}</div>
        : <div className="truncate opacity-60">{node.node_type}</div>}
      {hasChildren && (
        <button className="nodrag absolute -right-2 -top-2 rounded-full border border-slate-300 bg-white p-0.5 text-slate-700 shadow dark:border-slate-600 dark:bg-slate-700 dark:text-slate-100"
          aria-label={collapsed ? "Expand subtree" : "Collapse subtree"}
          onClick={(e) => { e.stopPropagation(); onToggle(node.id); }}>
          {collapsed ? <Plus className="h-3 w-3" /> : <Minus className="h-3 w-3" />}
        </button>
      )}
      <Handle type="source" position={Position.Bottom} className="!h-2 !w-2 !bg-slate-400" />
    </div>
  );
}
