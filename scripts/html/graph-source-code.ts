import { parseSync } from "@swc/core";
import { appendSyntaxReferences } from "./graph-ast-syntax";
import { biomeContextCommand, standardBiomeToolCommands } from "./graph-biome-tools";
import type { DomainProcessRoute } from "./graph-child-interpreter";
import { astNodes, childCode } from "./graph-child-interpreter";
import { CLASSIC_FACTS_CALLER } from "./graph-classic-facts";
import { MATHJAX_FACTS_CALLER } from "./graph-classic-mathjax-facts";
import { NATIVE_WIDTH_HASH_CALLER } from "./graph-facts-width";
import {
  drawioCandidateExecutions,
  duplicationFixtureExecutions,
} from "./graph-fixture-executions";
import { gitSourceInventoryCalls, semanticFixtureImports } from "./graph-fixture-inventory";
import type { SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import { nativeConsumerCall } from "./graph-native-consumer-calls";
import { HTML_NATIVE_CONSUMERS } from "./graph-native-consumers";
import { domainProcessRoute } from "./graph-native-frame-argv";
import { typeScriptQueryCall } from "./graph-native-unit";
import {
  bindExternalCall,
  HOST_EVIDENCE_SOURCE_AST_SHA256,
  hostEvidenceSourceVerified,
  processApiEscaped,
  reviewedBunSpyArguments,
} from "./graph-process-escapes";
import { callCode } from "./graph-process-routes";
import { ownedRtkProxyDryRunCallVerified } from "./graph-rtk-process";
import { nodePathBindings, processBindings } from "./graph-shell-process";
import type { ResolvedStaticBindings, StaticStringBinding } from "./graph-static-bindings";
import {
  callStaticBindings,
  executionBlocks,
  staticConstStringBindings,
} from "./graph-static-bindings";

export function sourceCode(source: string, context?: SourceCodeContext): string[] {
  return sourceCodeFromModule(
    source,
    context,
    parseSync(source, { syntax: "typescript", tsx: true }),
  );
}

export function sourceCodeFromModule(
  source: string,
  context: SourceCodeContext | undefined,
  module: ReturnType<typeof parseSync>,
): string[] {
  const result: string[] = [];
  const moduleRecord = module as unknown as Record<string, unknown>;
  const bindings = nodePathBindings(moduleRecord);
  const processes = processBindings(moduleRecord);
  const preparedSource =
    context?.name !== undefined && hostEvidenceSourceVerified(context.name, source);
  if (
    context?.name &&
    Object.hasOwn(HOST_EVIDENCE_SOURCE_AST_SHA256, context.name) &&
    !preparedSource
  )
    result.push("!unresolved-executable");
  const spyArguments = reviewedBunSpyArguments(moduleRecord);
  const domain = domainProcessRoute(moduleRecord, source, context);
  if (unresolvedDomainRoute(context, domain)) result.push("!unresolved-executable");
  const nativeCall = nativeConsumerCall(moduleRecord, source, processes, context);
  if (HTML_NATIVE_CONSUMERS.some((entry) => entry.caller === context?.name) && !nativeCall)
    result.push("!unresolved-executable");
  const toolCall = typeScriptQueryCall(moduleRecord, context);
  const biomeCommand = biomeContextCommand(moduleRecord, context);
  const duplicationExecutions = duplicationFixtureExecutions(moduleRecord, context);
  result.push(...duplicationExecutions.errors);
  const fixtureImports = new Map([
    ...semanticFixtureImports(moduleRecord, context),
    ...duplicationExecutions.calls,
    ...drawioCandidateExecutions(moduleRecord, source, context, processes),
  ]);
  const ownedRtkProxyDryRunCalls = astNodes(moduleRecord).filter((node) =>
    ownedRtkProxyDryRunCallVerified(node, context, processes, moduleRecord),
  );
  const ownedRtkCapacityCalls = ownedRtkProxyDryRunCalls.filter((node) => {
    const args = Array.isArray(node.arguments) ? node.arguments : [];
    const elements = object(object(args[1])?.expression)?.elements;
    return (
      Array.isArray(elements) && literal(object(elements[1])?.expression) === "build-capacity-check"
    );
  });
  const registeredExternalCalls = new Set([
    ...standardBiomeToolCommands(moduleRecord, context),
    ...gitSourceInventoryCalls(moduleRecord, context),
    ...(ownedRtkProxyDryRunCalls.length === 2 && ownedRtkCapacityCalls.length === 1
      ? ownedRtkProxyDryRunCalls
      : []),
  ]);
  const standardBiomeCommand = biomeContextCommand(
    moduleRecord,
    context,
    "collectStandardUnusedRawBiome",
  );
  if (context?.name === "scripts/quality/owned-type-projects.ts" && !toolCall)
    result.push("!unresolved-executable");
  if (context?.name === "scripts/runtime-bundles/unused-diagnostics.ts" && !biomeCommand)
    result.push("!unresolved-executable");
  let staticContext:
    | { blocks: WeakMap<object, object>; bindings: Map<string, StaticStringBinding> }
    | undefined;
  const staticForCall = (node: Record<string, unknown>): ResolvedStaticBindings => {
    if (!staticContext) {
      const blocks = executionBlocks(moduleRecord);
      staticContext = { blocks, bindings: staticConstStringBindings(moduleRecord, blocks) };
    }
    return callStaticBindings(node, staticContext.bindings, staticContext.blocks);
  };
  const regularCallReferences = (node: Record<string, unknown>): string[] => {
    if (node === biomeCommand?.call)
      return childCode(biomeCommand.array, bindings, staticForCall(node));
    if (node === standardBiomeCommand?.call) return [];
    const references = callCode(node, bindings, () => staticForCall(node), processes, domain);
    return preparedSource
      ? references.filter((name) => name !== "!unresolved-executable")
      : references;
  };
  const externalToolReferences = (node: Record<string, unknown>): string[] =>
    bindExternalCall(node, toolCall, moduleRecord, source, context)
      ? []
      : ["!unresolved-external-tool"];
  const referencesForCall = (node: Record<string, unknown>): string[] => {
    if (fixtureImports.has(node)) return fixtureImports.get(node) ?? [];
    if (registeredExternalCalls.has(node)) return [];
    if (nativeCall?.calls.has(node)) return [nativeCall.entrypoint];
    if (node === toolCall) return externalToolReferences(node);
    return regularCallReferences(node);
  };
  appendSyntaxReferences(
    result,
    moduleRecord,
    referencesForCall,
    ({ node, parent, grandparent }) =>
      !preparedSource &&
      !spyArguments.has(node) &&
      processApiEscaped(node, parent, grandparent, processes),
  );
  return result;
}

export function unresolvedDomainRoute(
  context: SourceCodeContext | undefined,
  domain: DomainProcessRoute,
): boolean {
  const name = context?.name;
  return [
    [name === NATIVE_WIDTH_HASH_CALLER, !domain.nativeWidthCall && !domain.nativeWidthConsumerCall],
    [name === CLASSIC_FACTS_CALLER, !domain.classicFactsCall],
    [name === MATHJAX_FACTS_CALLER, !domain.mathjaxFactsCall],
    [name === "scripts/mermaid/native-frame-evidence.ts", !domain.nativeFrameCall],
  ].some(([matched, missing]) => matched === true && missing === true);
}

export function justRecipes(source: string): Map<string, string> {
  const result = new Map<string, string>();
  let current = "";
  for (const line of source.split("\n")) {
    const header = /^([\w-]+)(?:\s+[^:]*)?:(?![=])\s*(.*)$/.exec(line);
    if (header?.[1]) {
      current = header[1];
      result.set(current, header[2] ? `just ${header[2]}` : "");
    } else if (/^\s+\S/.test(line) && current)
      result.set(current, `${result.get(current)}\n${line}`);
    else if (/^\S/.test(line) && !line.startsWith("#")) current = "";
  }
  return result;
}
