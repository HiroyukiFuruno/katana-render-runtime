import { identifierKey, literal, object } from "./graph-foundation";

export function nodePathBindings(module: Record<string, unknown>): Set<string> {
  const body = Array.isArray(module.body) ? module.body : [];
  return new Set(
    body.flatMap((value) => {
      const node = object(value);
      if (
        node?.type !== "ImportDeclaration" ||
        node.typeOnly ||
        literal(node.source) !== "node:path"
      )
        return [];
      const specifiers = Array.isArray(node.specifiers) ? node.specifiers : [];
      return specifiers.flatMap((value) => {
        const specifier = object(value);
        if (
          !["ImportDefaultSpecifier", "ImportNamespaceSpecifier"].includes(String(specifier?.type))
        )
          return [];
        return identifierKey(specifier?.local) ?? [];
      });
    }),
  );
}

export type ProcessBinding = { method: string; api: "node" | "bun" };

export const processMethods = [
  "spawn",
  "spawnSync",
  "execFile",
  "execFileSync",
  "exec",
  "execSync",
];

export const nodeProcessModules = ["node:child_process", "child_process"];

export function processBindings(module: Record<string, unknown>): Map<string, ProcessBinding> {
  const body = Array.isArray(module.body) ? module.body : [];
  return new Map(
    body.flatMap((value): [string, ProcessBinding][] => {
      const node = object(value);
      if (
        node?.type !== "ImportDeclaration" ||
        node.typeOnly ||
        !["node:child_process", "child_process", "bun"].includes(literal(node.source) ?? "")
      )
        return [];
      const specifiers = Array.isArray(node.specifiers) ? node.specifiers : [];
      return specifiers.flatMap((value): [string, ProcessBinding][] => {
        const specifier = object(value);
        const key = identifierKey(specifier?.local);
        if (!key || specifier?.isTypeOnly) return [];
        const method =
          specifier?.type === "ImportSpecifier"
            ? String(object(specifier.imported)?.value ?? object(specifier.local)?.value)
            : "*";
        return [[key, { method, api: literal(node.source) === "bun" ? "bun" : "node" }]];
      });
    }),
  );
}

export function processMethod(
  callee: Record<string, unknown> | undefined,
  bindings: Map<string, ProcessBinding>,
): ProcessBinding | undefined {
  if (callee?.type === "Identifier") return bindings.get(identifierKey(callee) ?? "");
  if (callee?.type !== "MemberExpression") return undefined;
  const key = identifierKey(callee.object);
  const binding = bindings.get(key ?? "");
  if (key !== "Bun:1" && binding?.method !== "*") return undefined;
  return object(callee.property)?.type === "Identifier"
    ? {
        method: String(object(callee.property)?.value),
        api: key === "Bun:1" ? "bun" : (binding?.api ?? "node"),
      }
    : undefined;
}

export const RTK_PROXY_DRY_RUN_RECIPES = [
  "html-input-state-fidelity-check",
  "html-input-state-fidelity-interim-check",
  "html-input-state-fidelity-release95-check",
  "html-dynamic-fidelity-check",
  "html-dynamic-fidelity-interim-check",
  "html-dynamic-fidelity-release95-check",
  "html-fidelity-check",
  "html-fidelity-interim-check",
  "html-fidelity-release95-check",
  "html-fidelity-check-owned",
  "html-fidelity-interim-check-owned",
  "html-fidelity-release95-check-owned",
  "build-capacity-check",
] as const;
