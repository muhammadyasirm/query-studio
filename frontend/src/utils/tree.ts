import type { AstNode } from "../types/api";

export function findNode(root: AstNode | null, id: string | null): AstNode | null {
  if (!root || !id) return null;
  if (root.id === id) return root;
  for (const child of root.children) {
    const hit = findNode(child, id);
    if (hit) return hit;
  }
  return null;
}

/** Ids of nodes with children at depth >= minDepth (used to collapse big trees). */
export function deepParentIds(root: AstNode, minDepth: number): string[] {
  const out: string[] = [];
  const walk = (n: AstNode, depth: number) => {
    if (n.children.length && depth >= minDepth) out.push(n.id);
    n.children.forEach((c) => walk(c, depth + 1));
  };
  walk(root, 0);
  return out;
}

export function countNodes(root: AstNode): number {
  return 1 + root.children.reduce((s, c) => s + countNodes(c), 0);
}

export function lineAt(sql: string, line: number | null): string | null {
  if (!line) return null;
  return sql.split("\n")[line - 1] ?? null;
}
