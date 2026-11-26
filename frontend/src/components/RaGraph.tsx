import { useEffect, useMemo, useState } from "react";
import { Background, Controls, MiniMap, ReactFlow, ReactFlowProvider, useReactFlow, type Edge } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Check, Copy } from "lucide-react";
import { RA_NODE_SIZE, RaNodeCard, type RaFlowNode } from "./nodes/RaNodeCard";
import type { RaNode, RaResult } from "../types/api";
import { layoutTree } from "../utils/layout";
import { copyText } from "../utils/clipboard";
import { useToast } from "./ToastProvider";

const nodeTypes = { ra: RaNodeCard };

function findRa(root: RaNode, id: string | null): RaNode | null {
  if (!id) return null;
  if (root.id === id) return root;
  for (const c of root.children) { const hit = findRa(c, id); if (hit) return hit; }
  return null;
}

function Inner({ result, dark }: { result: RaResult; dark: boolean }) {
  const { fitView } = useReactFlow();
  const toast = useToast();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const { nodes, edges } = useMemo(() => {
    const ns: RaFlowNode[] = [];
    const es: Edge[] = [];
    const walk = (n: RaNode, parent?: string) => {
      ns.push({ id: n.id, type: "ra", position: { x: 0, y: 0 }, data: { node: n, selected: n.id === selectedId } });
      if (parent) es.push({ id: `${parent}-${n.id}`, source: parent, target: n.id, type: "smoothstep" });
      n.children.forEach((c) => walk(c, n.id));
    };
    walk(result.tree);
    return { nodes: layoutTree(ns, es, RA_NODE_SIZE.width, RA_NODE_SIZE.height), edges: es };
  }, [result, selectedId]);

  useEffect(() => {
    const t = window.setTimeout(() => fitView({ padding: 0.2, duration: 300 }), 60);
    return () => window.clearTimeout(t);
  }, [nodes.length, fitView]);

  const selected = findRa(result.tree, selectedId);
  const copy = async () => {
    const ok = await copyText(result.expression);
    setCopied(ok);
    toast(ok ? "success" : "error", ok ? "Expression copied" : "Copy failed");
    window.setTimeout(() => setCopied(false), 1500);
  };
  return (
    <div className="space-y-3">
      <div className="grid gap-3 lg:grid-cols-[1fr_16rem]">
        <div className="h-[520px] overflow-hidden rounded-xl border border-slate-200 dark:border-slate-700">
          <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.1}
            colorMode={dark ? "dark" : "light"} nodesDraggable={false} nodesConnectable={false}
            onNodeClick={(_, n) => setSelectedId(n.id)} onPaneClick={() => setSelectedId(null)}>
            <Background gap={18} /><Controls showInteractive={false} /><MiniMap pannable zoomable />
          </ReactFlow>
        </div>
        <aside className="card p-3 text-sm" aria-label="Operator inspector">
          <h3 className="mb-2 font-semibold">Operator inspector</h3>
          {selected ? (
            <div className="space-y-1.5">
              <p className="text-2xl">{selected.symbol} <span className="text-sm capitalize">{selected.operator.replace("_", " ")}</span></p>
              {selected.args.length ? selected.args.map((a, i) => <p key={i} className="break-words font-mono text-xs">{a}</p>)
                : <p className="text-slate-500">No arguments</p>}
            </div>
          ) : <p className="text-slate-500">Click an operator to see its full arguments. Data flows from the leaves (relations) up to the root.</p>}
        </aside>
      </div>
      <div className="card p-3">
        <div className="mb-1 flex items-center justify-between">
          <h3 className="text-sm font-semibold">Formal expression</h3>
          <button className="btn btn-ghost !px-2 !py-1 text-xs" onClick={copy}>
            {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}Copy</button>
        </div>
        <pre className="overflow-x-auto whitespace-pre-wrap break-words rounded-lg bg-slate-100 p-3 font-mono text-sm dark:bg-slate-800">{result.expression}</pre>
      </div>
    </div>
  );
}

export function RaGraph(props: { result: RaResult; dark: boolean }) {
  return <ReactFlowProvider><Inner {...props} /></ReactFlowProvider>;
}
