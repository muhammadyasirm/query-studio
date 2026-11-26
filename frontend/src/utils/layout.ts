import dagre from "@dagrejs/dagre";
import type { Edge, Node } from "@xyflow/react";

/** Top-to-bottom tree layout using dagre. Returns nodes with positions set. */
export function layoutTree<N extends Node>(nodes: N[], edges: Edge[], width: number, height: number): N[] {
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: "TB", nodesep: 28, ranksep: 56 });
  nodes.forEach((n) => g.setNode(n.id, { width, height }));
  edges.forEach((e) => g.setEdge(e.source, e.target));
  dagre.layout(g);
  return nodes.map((n) => {
    const p = g.node(n.id);
    return { ...n, position: { x: p.x - width / 2, y: p.y - height / 2 } };
  });
}
