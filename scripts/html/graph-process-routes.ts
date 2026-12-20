import { callArguments } from "./graph-ast-syntax";
import type { DomainProcessRoute } from "./graph-child-interpreter";
import { childCode, execFileCode } from "./graph-child-interpreter";
import { literal, object } from "./graph-foundation";
import { domainProcessCode, importedCallCode } from "./graph-native-frame-argv";
import type { ProcessBinding } from "./graph-shell-process";
import { identifierKey, processMethod, processMethods } from "./graph-shell-process";
import type { ResolvedStaticBindings } from "./graph-static-bindings";

export function callCode(
  node: Record<string, unknown>,
  bindings: Set<string>,
  staticBindings: () => ResolvedStaticBindings,
  processes: Map<string, ProcessBinding>,
  domain: DomainProcessRoute,
): string[] {
  if (
    node === domain.nativeWidthCall ||
    node === domain.nativeWidthConsumerCall ||
    node === domain.classicFactsCall ||
    node === domain.mathjaxFactsCall ||
    node === domain.unitProgramCall ||
    node === domain.nativeFrameCall ||
    node === domain.chromeFontIdentityProbeCall
  )
    return [];
  const callee = object(node.callee);
  const args = Array.isArray(node.arguments) ? node.arguments : [];
  const first = object(args[0])?.expression;
  const imported = importedCallCode(callee, first);
  if (imported) return imported;
  const binding = processMethod(callee, processes);
  const method = binding?.method;
  if (!processMethods.includes(String(method)))
    return binding?.api === "node" ? ["!unresolved-executable"] : [];
  if (args.some((arg) => object(arg)?.spread)) return ["!unresolved-executable"];
  if (
    binding?.api === "node" &&
    ["spawn", "spawnSync", "execFile", "execFileSync"].includes(String(method))
  ) {
    const resolved = domainProcessCode(node, domain);
    if (resolved !== undefined) return resolved;
    return execFileCode(args, bindings, staticBindings());
  }
  return childCode(first, bindings, staticBindings());
}

export function directCallOf(
  node: Record<string, unknown>,
  parent: Record<string, unknown> | undefined,
): boolean {
  return parent?.type === "CallExpression" && parent.callee === node;
}

export function nodeProcessEscaped(
  node: Record<string, unknown>,
  parent: Record<string, unknown> | undefined,
  grandparent: Record<string, unknown> | undefined,
  binding: ProcessBinding,
  processes: Map<string, ProcessBinding>,
): boolean {
  // importの束縛を別名・引数・computed accessへ渡す経路は静的な直接呼出しではない。
  if (binding.method !== "*")
    return !(directCallOf(node, parent) && processMethods.includes(binding.method));
  return !(
    parent?.type === "MemberExpression" &&
    parent.object === node &&
    directCallOf(parent, grandparent) &&
    processMethods.includes(processMethod(parent, processes)?.method ?? "")
  );
}

export function isTypeofReference(
  node: Record<string, unknown>,
  parent: Record<string, unknown> | undefined,
): boolean {
  return (
    parent?.type === "UnaryExpression" && parent.operator === "typeof" && parent.argument === node
  );
}

export function bunNamespaceEscaped(
  node: Record<string, unknown>,
  parent: Record<string, unknown> | undefined,
  processes: Map<string, ProcessBinding>,
): boolean {
  const key = identifierKey(node);
  const binding = processes.get(key ?? "");
  if (key !== "Bun:1" && !(binding?.api === "bun" && binding.method === "*")) return false;
  if (isTypeofReference(node, parent)) return false;
  // named member は既存の process method 検査へ渡し、namespace 全体の別名化は拒否する。
  return !(
    parent?.type === "MemberExpression" &&
    parent.object === node &&
    object(parent.property)?.type === "Identifier"
  );
}

export function globalBunReference(node: Record<string, unknown>): boolean {
  if (node.type !== "MemberExpression" || identifierKey(node.object) !== "globalThis:1")
    return false;
  const property = object(node.property);
  return property?.type === "Identifier"
    ? property.value === "Bun"
    : property?.type === "Computed" && literal(property.expression) === "Bun";
}

export function bunSpyArgument(
  value: unknown,
  spyOn: string,
  assigned: Set<string>,
): { key: string; target: object } | undefined {
  const variable = object(value);
  const key = identifierKey(variable?.id);
  const initializer = object(variable?.init);
  const implementation = object(initializer?.callee);
  const call = object(implementation?.object);
  const args = callArguments(call, spyOn);
  const mockArgs = Array.isArray(initializer?.arguments) ? initializer.arguments : [];
  if (
    !key ||
    assigned.has(key) ||
    initializer?.type !== "CallExpression" ||
    implementation?.type !== "MemberExpression" ||
    object(implementation.property)?.type !== "Identifier" ||
    object(implementation.property)?.value !== "mockImplementation" ||
    mockArgs.length !== 1 ||
    object(mockArgs[0])?.spread ||
    args?.length !== 2 ||
    identifierKey(args[0]) !== "Bun:1" ||
    literal(args[1]) !== "spawn"
  )
    return undefined;
  const target = object(args[0]);
  return target ? { key, target } : undefined;
}
