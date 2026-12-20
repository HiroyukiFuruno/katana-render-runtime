import { astNodes, type DomainProcessRoute } from "./graph-ast-nodes";
import { functionNamed } from "./graph-ast-syntax";
import { memberOf } from "./graph-ast-syntax-helpers";
import { nativeWidthHashCall } from "./graph-classic-facts";
import { classicFactsCall } from "./graph-classic-mathjax-facts";
import { nativeWidthConsumerFactsCall } from "./graph-facts-width";
import { identifierUsesAre } from "./graph-facts-width-analysis";
import { identifierKey, object, type SourceCodeContext } from "./graph-foundation";
import { mathjaxFactsCall } from "./graph-mathjax-native";
import { nativeParameterKey } from "./graph-native-consumers";
import {
  nativeFrameArgvElements,
  nativeFrameMutatesArgv,
  nativeFrameParametersAreSafe,
} from "./graph-native-frame-argv";
import {
  namedMemberChain,
  nativeFrameConstVariable,
  nativeFrameMemberChain,
} from "./graph-native-frame-members";
import { chromeFontIdentityProbeCall } from "./graph-runtime-assets";
import { runtimeAssetCompressorUnitCall } from "./graph-runtime-unit-routes";

export function registeredProcessRoute(
  module: Record<string, unknown>,
  source: string,
  context: SourceCodeContext | undefined,
): DomainProcessRoute | undefined {
  const mathjaxCall = mathjaxFactsCall(module, context);
  if (mathjaxCall) return { mathjaxFactsCall: mathjaxCall };
  const classicCall = classicFactsCall(module, context);
  if (classicCall) return { classicFactsCall: classicCall };
  const nativeWidthCall = nativeWidthHashCall(module, context);
  const nativeWidthConsumerCall = nativeWidthConsumerFactsCall(module, context);
  if (nativeWidthCall && nativeWidthConsumerCall)
    return { nativeWidthCall, nativeWidthConsumerCall };
  if (nativeWidthCall || nativeWidthConsumerCall) return undefined;
  const chromeFontProbe = chromeFontIdentityProbeCall(module, context);
  if (chromeFontProbe) return { chromeFontIdentityProbeCall: chromeFontProbe };
  const compressorCall = runtimeAssetCompressorUnitCall(module, source, context);
  if (compressorCall) return { unitProgramCall: compressorCall };
  const nativeFrameCall = nativeFrameCaptureCall(module, context);
  return nativeFrameCall ? { nativeFrameCall } : undefined;
}

export function nativeFrameCaptureCall(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Record<string, unknown> | undefined {
  if (context?.name !== "scripts/mermaid/native-frame-evidence.ts") return undefined;
  const capture = functionNamed(module, "captureRow");
  if (!capture) return undefined;
  const calls = astNodes(capture).filter(
    (node) => node.type === "CallExpression" && memberOf(object(node.callee), "Bun:1", "spawnSync"),
  );
  const call = calls.length === 1 ? calls[0] : undefined;
  if (!call || !nativeFrameCaptureShape(capture, call)) return undefined;
  return call;
}

export function nativeFrameCaptureShape(
  fn: Record<string, unknown>,
  call: Record<string, unknown>,
): boolean {
  const args = Array.isArray(call.arguments) ? call.arguments : [];
  const argvArgument = object(object(args[0])?.expression);
  const argvDeclaration = nativeFrameConstVariable(fn, "argv");
  const argvIdentifier = object(argvDeclaration?.id);
  const argvArray = object(argvDeclaration?.init);
  const elements: Record<string, unknown>[] = Array.isArray(argvArray?.elements)
    ? argvArray.elements
        .map(object)
        .filter((element): element is Record<string, unknown> => !!element)
    : [];
  if (
    args.length !== 2 ||
    !argvArgument ||
    argvArgument?.type !== "Identifier" ||
    argvArgument.value !== "argv" ||
    !argvDeclaration ||
    !argvIdentifier ||
    argvIdentifier.type !== "Identifier" ||
    elements.length !== 13 ||
    elements.some((element) => element?.type === "SpreadElement" || element?.spread != null) ||
    !nativeFrameArgvElements(fn, elements)
  )
    return false;
  const argvKey = identifierKey(argvDeclaration.id);
  const returnedArgv = astNodes(fn)
    .filter((node) => node.type === "ReturnStatement")
    .flatMap((node) => astNodes(node.argument))
    .find((node) => identifierKey(node) === argvKey);
  if (
    !argvKey ||
    !returnedArgv ||
    !identifierUsesAre(fn, argvKey, [argvIdentifier, argvArgument, returnedArgv]) ||
    nativeFrameMutatesArgv(fn, argvKey) ||
    !nativeFrameParametersAreSafe(fn)
  )
    return false;
  const options = object(object(args[1])?.expression);
  const properties = Array.isArray(options?.properties)
    ? options.properties.map(object).filter((value): value is Record<string, unknown> => !!value)
    : [];
  const property = (name: string) =>
    properties.find(
      (entry) =>
        entry.type === "KeyValueProperty" &&
        object(entry.key)?.type === "Identifier" &&
        object(entry.key)?.value === name,
    );
  return (
    properties.length === 2 &&
    nativeFrameMemberChain(object(property("cwd")?.value), nativeParameterKey(fn, 0), "root") &&
    namedMemberChain(object(property("env")?.value), ["process", "env"])
  );
}
