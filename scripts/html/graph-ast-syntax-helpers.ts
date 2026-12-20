import { identifierKey, literal, object } from "./graph-foundation";
import { nodeProcessModules } from "./graph-shell-process";

export function declarationCode(node: Record<string, unknown>): string[] {
  if (node.type === "TsImportEqualsDeclaration") {
    const reference = object(node.moduleRef);
    if (reference?.type !== "TsExternalModuleReference") return [];
    const name = literal(reference.expression);
    if (!name) return ["!unresolved-import"];
    return !node.isTypeOnly && nodeProcessModules.includes(name)
      ? [name, "!unresolved-executable"]
      : [name];
  }
  if (
    !["ImportDeclaration", "ExportAllDeclaration", "ExportNamedDeclaration"].includes(
      String(node.type),
    )
  )
    return [];
  const name = literal(node.source);
  if (!name) return [];
  return node.type !== "ImportDeclaration" && !node.typeOnly && nodeProcessModules.includes(name)
    ? [name, "!unresolved-executable"]
    : [name];
}

export function parameterKey(
  fn: Record<string, unknown> | undefined,
  index: number,
): string | undefined {
  const params = Array.isArray(fn?.params) ? fn.params : [];
  return identifierKey(object(params[index])?.pat);
}

export function importKey(
  module: Record<string, unknown>,
  source: string,
  name: string,
): string | undefined {
  const body = Array.isArray(module.body) ? module.body : [];
  for (const value of body) {
    const node = object(value);
    if (node?.type !== "ImportDeclaration" || node.typeOnly || literal(node.source) !== source)
      continue;
    const specifiers = Array.isArray(node.specifiers) ? node.specifiers : [];
    const selected = specifiers
      .map(object)
      .find(
        (specifier) =>
          specifier?.type === "ImportSpecifier" &&
          !specifier.isTypeOnly &&
          (object(specifier.imported)?.value ?? object(specifier.local)?.value) === name,
      );
    if (selected) return identifierKey(selected.local);
  }
  return undefined;
}

export function callArguments(value: unknown, key: string | undefined): unknown[] | undefined {
  let node = object(value);
  if (node?.type === "AwaitExpression") node = object(node.argument);
  if (!key || node?.type !== "CallExpression" || identifierKey(node.callee) !== key)
    return undefined;
  const args = Array.isArray(node.arguments) ? node.arguments : [];
  return args.some((arg) => object(arg)?.spread)
    ? undefined
    : args.map((arg) => object(arg)?.expression);
}

export function memberOf(value: unknown, key: string | undefined, property: string): boolean {
  const node = object(value);
  return (
    key !== undefined &&
    node?.type === "MemberExpression" &&
    identifierKey(node.object) === key &&
    object(node.property)?.type === "Identifier" &&
    object(node.property)?.value === property
  );
}
