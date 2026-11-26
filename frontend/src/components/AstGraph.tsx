import { useCallback, useEffect, useMemo, useState } from "react";
import { Background, Controls, MiniMap, ReactFlow, ReactFlowProvider, useReactFlow, type Edge } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { ChevronsDownUp, ChevronsUpDown } from "lucide-react";
import { AstNodeCard, type AstFlowNode } from "./nodes/AstNodeCard";
import type { AstNode } from "../types/api";
import { layoutTree } from "../utils/layout";
import { countNodes, deepParentIds, findNode } from "../utils/tree";

const nodeTypes = { ast: AstNodeCard };
const LARGE_TREE = 120;
const COLLAPSE_DEPTH = 4;

interface Props {
  ast: AstNode;
  highlightIds: string[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  dark: boolean;
}

function Inner({ ast, highlightIds, selectedId, onSelect, dark }: Props) {
  const { fitView } = useReactFlow();
  const [collapsed, setCollapsed] = useState<Set<string>>(
    () => new Set(countNodes(ast) > LARGE_TREE ? deepParentIds(ast, COLLAPSE_DEPTH) : []));
  const toggle = useCallback((id: string) => setCollapsed((prev) => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  }), []);

  const { nodes, edges } = useMemo(() => {
    const highlight = new Set(highlightIds);
    const ns: AstFlowNode[] = [];
    const es: Edge[] = [];
    const walk = (n: AstNode, parent?: string) => {
      const isCollapsed = collapsed.has(n.id);
      ns.push({
        id: n.id, type: "ast", position: { x: 0, y: 0 },
        data: { node: n, hasChildren: n.children.length > 0, collapsed: isCollapsed,
                highlighted: highlight.has(n.id), selected: n.id === selectedId, onToggle: toggle },
      });
      if (parent) es.push({ id: `${parent}-${n.id}`, source: parent, target: n.id, type: "smoothstep" });
      if (!isCollapsed) n.children.forEach((c) => walk(c, n.id));
    };
    walk(ast);
    return { nodes: layoutTree(ns, es, 190, 64), edges: es };
  }, [ast, collapsed, highlightIds, selectedId, toggle]);

  useEffect(() => {
    const t = window.setTimeout(() => fitView({ padding: 0.2, duration: 300 }), 60);
    return () => window.clearTimeout(t);
  }, [nodes.length, fitView]);

  const selected = findNode(ast, selectedId);
  return (
    <div className="grid gap-3 lg:grid-cols-[1fr_16rem]">
      <div className="relative h-[520px] overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700">
        <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.1}
          colorMode={dark ? "dark" : "light"} nodesDraggable={false} nodesConnectable={false}
          onNodeClick={(_, n) => onSelect(n.id)} onPaneClick={() => onSelect(null)}>
          <Background gap={18} />
          <Controls showInteractive={false} />
          <MiniMap pannable zoomable />
        </ReactFlow>
        <div className="absolute left-2 top-2 z-10 flex gap-1">
          <button className="btn btn-ghost !px-2 !py-1 text-xs" onClick={() => setCollapsed(new Set())}>
            <ChevronsUpDown className="h-3.5 w-3.5" />Expand all</button>
          <button className="btn btn-ghost !px-2 !py-1 text-xs" onClick={() => setCollapsed(new Set(deepParentIds(ast, 1)))}>
            <ChevronsDownUp className="h-3.5 w-3.5" />Collapse</button>
        </div>
      </div>
      <aside className="card p-3 text-sm" aria-label="Node inspector">
        <h3 className="mb-2 font-semibold">Node inspector</h3>
        {selected ? (
          <dl className="space-y-1.5">
            {([["Label", selected.label], ["Type", selected.node_type], ["Value", selected.value ?? "—"],
               ["Children", String(selected.children.length)], ["Id", selected.id]] as const).map(([k, v]) => (
              <div key={k}><dt className="text-xs uppercase text-slate-500">{k}</dt>
                <dd className="break-words font-mono text-xs">{v}</dd></div>
            ))}
          </dl>
        ) : <p className="text-slate-500">Click a node to inspect it. Red-ringed nodes are flagged by semantic analysis.</p>}
      </aside>
    </div>
  );
}

export function AstGraph(props: Props) {
  return <ReactFlowProvider><Inner {...props} /></ReactFlowProvider>;
}
