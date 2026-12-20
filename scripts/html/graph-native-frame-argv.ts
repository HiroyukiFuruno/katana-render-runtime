import {
  collectorSourceVerified,
  nativeProducerVerified,
  unchangedParameter,
} from "./graph-ast-analysis";
import { callArguments, functionNamed, memberOf, parameterKey } from "./graph-ast-syntax";
import type { DomainProcessRoute } from "./graph-child-interpreter";
import { astNodes } from "./graph-child-interpreter";
import type { SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import { nativeParameterKey } from "./graph-native-consumers";
import {
  nativeFrameMemberChain,
  nativeFrameStringMember,
  nativeFrameVariableKey,
  registeredProcessRoute,
} from "./graph-native-frames";
import { observerRouteVerified } from "./graph-native-unit";
import { nativeBatchUnitRoute, nativeUnitRoute } from "./graph-runtime-unit-routes";
import { identifierKey, nodeProcessModules } from "./graph-shell-process";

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

export function domainProcessRoute(
  module: Record<string, unknown>,
  source: string,
  context?: SourceCodeContext,
): DomainProcessRoute {
  const factsRoute = registeredProcessRoute(module, source, context);
  if (factsRoute) return factsRoute;
  const nativeRoute = nativeProcessRoute(module, source, context);
  if (nativeRoute) return nativeRoute;
  if (context) {
    const unitBinary = nativeUnitRoute(module, source, context);
    if (unitBinary) return { unitBinary };
  }
  if (context?.name === "scripts/mermaid/raster-browser-observation.ts") {
    const collector = collectorSourceVerified(module);
    const request = collector ? observerRouteVerified(module, collector) : undefined;
    if (collector && request) return { observerRequest: request, collector };
  }
  return {};
}

export function nativeProcessRoute(
  module: Record<string, unknown>,
  source: string,
  context?: SourceCodeContext,
): DomainProcessRoute | undefined {
  if (
    context?.name === "scripts/mermaid/native-cli-process.ts" &&
    context.importer === "scripts/mermaid/native-render-provenance.ts" &&
    nativeProducerVerified(context.read("scripts/mermaid/native-render-provenance.ts"))
  ) {
    const wrapper = functionNamed(module, "spawnNativeCli");
    const binary = parameterKey(wrapper, 0);
    return binary && unchangedParameter(wrapper, binary) ? { nativeBinary: binary } : {};
  }
  const batchUnitBinary = context ? nativeBatchUnitRoute(module, source, context) : undefined;
  if (batchUnitBinary) return { nativeBinary: batchUnitBinary };
  return undefined;
}

export function domainProcessCode(
  node: Record<string, unknown>,
  domain: DomainProcessRoute,
): string[] | undefined {
  const args = Array.isArray(node.arguments) ? node.arguments : [];
  if (args.some((arg) => object(arg)?.spread)) return undefined;
  if (node === domain.chromeFontIdentityProbeCall) return [];
  const binary = domain.nativeBinary ?? domain.unitBinary;
  if (binary && identifierKey(object(args[0])?.expression) === binary) return [];
  if (!memberOf(object(args[0])?.expression, domain.observerRequest, "observerPython"))
    return undefined;
  const array = object(object(args[1])?.expression);
  const elements = Array.isArray(array?.elements) ? array.elements : [];
  return array?.type === "ArrayExpression" &&
    !object(elements[0])?.spread &&
    callArguments(object(elements[0])?.expression, domain.collector)?.length === 0
    ? ["!execute-local:browser-process-observe.py"]
    : undefined;
}

export function importedCallCode(
  callee: Record<string, unknown> | undefined,
  first: unknown,
): string[] | undefined {
  if (!(callee?.type === "Import" || (callee?.type === "Identifier" && callee.value === "require")))
    return undefined;
  const name = literal(first);
  return nodeProcessModules.includes(name ?? "")
    ? [name ?? "!unresolved-import", "!unresolved-executable"]
    : [name ?? "!unresolved-import"];
}
