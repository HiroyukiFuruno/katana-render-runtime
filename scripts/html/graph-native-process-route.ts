import {
  collectorSourceVerified,
  nativeProducerVerified,
  unchangedParameter,
} from "./graph-ast-analysis";
import type { DomainProcessRoute } from "./graph-ast-nodes";
import { functionNamed } from "./graph-ast-syntax";
import { callArguments, memberOf, parameterKey } from "./graph-ast-syntax-helpers";
import { identifierKey, literal, object, type SourceCodeContext } from "./graph-foundation";
import { registeredProcessRoute } from "./graph-native-frames";
import { observerRouteVerified } from "./graph-native-unit";
import { nativeBatchUnitRoute, nativeUnitRoute } from "./graph-runtime-unit-routes";
import { nodeProcessModules } from "./graph-shell-process";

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
