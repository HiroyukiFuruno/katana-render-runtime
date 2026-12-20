import { object } from "./graph-foundation";

export interface DomainProcessRoute {
  nativeBinary?: string;
  unitBinary?: string;
  unitProgramCall?: Record<string, unknown>;
  chromeFontIdentityProbeCall?: Record<string, unknown>;
  observerRequest?: string;
  collector?: string;
  nativeWidthCall?: Record<string, unknown>;
  nativeWidthConsumerCall?: Record<string, unknown>;
  classicFactsCall?: Record<string, unknown>;
  mathjaxFactsCall?: Record<string, unknown>;
  nativeFrameCall?: Record<string, unknown>;
}

export function visitAstChildren(
  node: Record<string, unknown>,
  visit: (
    value: unknown,
    parent?: Record<string, unknown>,
    grandparent?: Record<string, unknown>,
  ) => void,
  parent?: Record<string, unknown>,
  grandparent?: Record<string, unknown>,
): void {
  for (const key in node) {
    if (!Object.hasOwn(node, key)) continue;
    const child = node[key];
    if (child !== null && typeof child === "object") visit(child, parent, grandparent);
  }
}

export const moduleAstNodes = new WeakMap<object, readonly Record<string, unknown>[]>();

export function astNodes(value: unknown): readonly Record<string, unknown>[] {
  const root = object(value);
  // WHY: 同じ構文木をローカルとCIの経路検査で参照する間だけ、全ノードの走査結果を再利用する。
  const module = root?.type === "Module" || root?.type === "Script" ? root : undefined;
  const cached = module && moduleAstNodes.get(module);
  if (cached) return cached;
  const nodes: Record<string, unknown>[] = [];
  const visit = (value: unknown): void => {
    if (Array.isArray(value)) {
      for (const child of value) visit(child);
      return;
    }
    const node = object(value);
    if (!node) return;
    nodes.push(node);
    visitAstChildren(node, visit);
  };
  visit(value);
  if (module) moduleAstNodes.set(module, nodes);
  return nodes;
}

export interface SourceSyntaxNode {
  node: Record<string, unknown>;
  parent: Record<string, unknown> | undefined;
  grandparent: Record<string, unknown> | undefined;
}

export const sourceSyntaxNodes = new WeakMap<object, readonly SourceSyntaxNode[]>();

export const sourceSyntaxTypes = new Set([
  "ImportDeclaration",
  "TsImportEqualsDeclaration",
  "ExportAllDeclaration",
  "ExportNamedDeclaration",
  "CallExpression",
  "Identifier",
  "MemberExpression",
]);
