import { astNodes } from "./graph-ast-nodes";
import { identifierKey, object } from "./graph-foundation";
import { nativeMemberChain } from "./graph-native-features";

export function namedMemberChain(value: unknown, parts: string[]): boolean {
  let node = object(value);
  const properties: string[] = [];
  while (node?.type === "MemberExpression") {
    const property = object(node.property);
    if (property?.type !== "Identifier") return false;
    properties.push(String(property.value));
    node = object(node.object);
  }
  return (
    node?.type === "Identifier" &&
    node.value === parts[0] &&
    properties.reverse().join(".") === parts.slice(1).join(".")
  );
}

export function nativeFrameConstVariable(
  fn: Record<string, unknown>,
  name: string,
): Record<string, unknown> | undefined {
  const declarations = astNodes(fn).flatMap((node) =>
    node.type === "VariableDeclaration" && node.kind === "const" && Array.isArray(node.declarations)
      ? node.declarations.map(object).filter((value): value is Record<string, unknown> => !!value)
      : [],
  );
  const matches = declarations.filter((declaration) => object(declaration.id)?.value === name);
  return matches.length === 1 ? matches[0] : undefined;
}

export function nativeFrameVariableKey(
  fn: Record<string, unknown>,
  name: string,
): string | undefined {
  const declaration = nativeFrameConstVariable(fn, name);
  return declaration ? identifierKey(declaration.id) : undefined;
}

export function nativeFrameStringMember(
  value: unknown,
  key: string | undefined,
  property: string,
): boolean {
  const call = object(value);
  const args = Array.isArray(call?.arguments) ? call.arguments : [];
  return (
    call?.type === "CallExpression" &&
    identifierKey(call.callee) === "String:1" &&
    args.length === 1 &&
    nativeFrameMemberChain(object(args[0])?.expression, key, property)
  );
}

export function nativeFrameMemberChain(
  value: unknown,
  key: string | undefined,
  ...properties: string[]
): boolean {
  return key !== undefined && nativeMemberChain(value, [key, ...properties]);
}
