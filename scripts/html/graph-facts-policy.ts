import { identifierKey, literal, object } from "./graph-foundation";

export const NATIVE_WIDTH_HASH_CALLER =
  "scripts/runtime-bundles/runtime-unused-native-width-hash.ts";

export function defaultImportBinding(
  module: Record<string, unknown>,
  source: string,
): { key: string; local: Record<string, unknown> } | undefined {
  const imports = (Array.isArray(module.body) ? module.body : [])
    .map(object)
    .filter(
      (node) =>
        node?.type === "ImportDeclaration" && !node.typeOnly && literal(node.source) === source,
    );
  if (imports.length !== 1) return undefined;
  const specifiers = Array.isArray(imports[0]?.specifiers) ? imports[0]?.specifiers : [];
  const defaults = specifiers.map(object).filter((node) => node?.type === "ImportDefaultSpecifier");
  const local = object(defaults[0]?.local);
  const key = identifierKey(local);
  return defaults.length === 1 && local && key ? { key, local } : undefined;
}
