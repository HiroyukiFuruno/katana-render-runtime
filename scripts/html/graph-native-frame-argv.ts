import { astNodes } from "./graph-ast-nodes";
import { memberOf } from "./graph-ast-syntax-helpers";
import { identifierKey, literal, object } from "./graph-foundation";
import { nativeParameterKey } from "./graph-native-consumers";
import {
  nativeFrameMemberChain,
  nativeFrameStringMember,
  nativeFrameVariableKey,
} from "./graph-native-frame-members";

export function nativeFrameArgvElements(
  fn: Record<string, unknown>,
  elements: Record<string, unknown>[],
): boolean {
  const options = nativeParameterKey(fn, 0);
  const wrapperPath = nativeFrameVariableKey(fn, "wrapperPath");
  const outputDirectory = nativeFrameVariableKey(fn, "outputDirectory");
  const frame = nativeFrameVariableKey(fn, "frame");
  return (
    nativeFrameMemberChain(object(elements[0]?.expression), options, "probeBinary", "path") &&
    literal(object(elements[1]?.expression)) === "--input" &&
    identifierKey(object(elements[2]?.expression)) === wrapperPath &&
    literal(object(elements[3]?.expression)) === "--output" &&
    identifierKey(object(elements[4]?.expression)) === outputDirectory &&
    literal(object(elements[5]?.expression)) === "--width" &&
    nativeFrameStringMember(elements[6]?.expression, frame, "width") &&
    literal(object(elements[7]?.expression)) === "--height" &&
    nativeFrameStringMember(elements[8]?.expression, frame, "height") &&
    literal(object(elements[9]?.expression)) === "--scale" &&
    nativeFrameStringMember(elements[10]?.expression, options, "scale") &&
    literal(object(elements[11]?.expression)) === "--scroll-y" &&
    nativeFrameStringMember(elements[12]?.expression, options, "scrollY")
  );
}

export function nativeFrameMutatesArgv(fn: Record<string, unknown>, key: string): boolean {
  return astNodes(fn).some((node) => {
    const callee = object(node.callee);
    return (
      (node.type === "AssignmentExpression" &&
        astNodes(node.left).some((target) => identifierKey(target) === key)) ||
      (node.type === "UpdateExpression" &&
        astNodes(node.argument).some((target) => identifierKey(target) === key)) ||
      (node.type === "CallExpression" &&
        callee?.type === "MemberExpression" &&
        memberOf(callee, key, String(object(callee.property)?.value)))
    );
  });
}

export function nativeFrameParametersAreSafe(fn: Record<string, unknown>): boolean {
  const params = Array.isArray(fn.params) ? fn.params.map(object) : [];
  return (
    params.length === 2 &&
    object(object(params[0])?.pat)?.value === "options" &&
    object(object(params[1])?.pat)?.value === "slug" &&
    !astNodes(fn).some(
      (node) =>
        node.type === "VariableDeclaration" &&
        Array.isArray(node.declarations) &&
        node.declarations.some((declaration) =>
          ["options", "String", "Bun"].includes(String(object(object(declaration)?.id)?.value)),
        ),
    )
  );
}
