import { unchangedParameter } from "./graph-ast-analysis";
import {
  callArguments,
  functionNamed,
  functionStatements,
  importKey,
  memberOf,
} from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import type { SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import { BIOME_CONTEXT_AST_SHA256, canonicalNativeUnitAstDigest } from "./graph-native-unit";
import { identifierKey, processMethod } from "./graph-shell-process";

export function biomeContextCommand(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
  functionName: "contextDiagnostics" | "collectStandardUnusedRawBiome" = "contextDiagnostics",
): { call: Record<string, unknown>; array: Record<string, unknown> } | undefined {
  const owner = functionName === "contextDiagnostics" ? "unused-diagnostics" : "unused-raw-report";
  if (context?.name !== `scripts/runtime-bundles/${owner}.ts`) return undefined;
  const fn = functionNamed(module, functionName);
  if (
    !fn ||
    (functionName === "contextDiagnostics" &&
      canonicalNativeUnitAstDigest(fn) !== BIOME_CONTEXT_AST_SHA256)
  )
    return undefined;
  if (
    astNodes(module).filter(
      (node) =>
        node.type === "FunctionDeclaration" &&
        identifierKey(node.identifier) === identifierKey(fn.identifier),
    ).length !== 1
  )
    return undefined;
  const nodes = astNodes(fn);
  const calls = nodes.filter(
    (node) => processMethod(object(node.callee), new Map())?.method === "spawnSync",
  );
  const call = calls.length === 1 ? calls[0] : undefined;
  const args = Array.isArray(call?.arguments) ? call.arguments : [];
  const key = identifierKey(object(args[0])?.expression);
  const statements = functionStatements(fn);
  const declarations = statements
    .filter((node) => node.type === "VariableDeclaration" && node.kind === "const")
    .flatMap((node) => (Array.isArray(node.declarations) ? node.declarations : []))
    .map(object)
    .filter((node) => identifierKey(node?.id) === key);
  const array = object(declarations[0]?.init);
  const selected =
    call &&
    key &&
    declarations.length === 1 &&
    array?.type === "ArrayExpression" &&
    unchangedParameter(fn, key) &&
    args.length === 2 &&
    !args.some((arg) => object(arg)?.spread)
      ? { call, array }
      : undefined;
  return selected &&
    (functionName === "contextDiagnostics" ||
      standardRawBiomeArrayVerified(fn, selected, key, context))
    ? selected
    : undefined;
}

export function standardRawBiomeArrayVerified(
  fn: Record<string, unknown>,
  selected: { call: Record<string, unknown>; array: Record<string, unknown> },
  key: string | undefined,
  context: SourceCodeContext,
): boolean {
  const elements = Array.isArray(selected.array.elements) ? selected.array.elements : [];
  const output = object(object(elements[4])?.expression);
  const parts = Array.isArray(output?.quasis) ? output.quasis : [];
  const expressions = Array.isArray(output?.expressions) ? output.expressions : [];
  const command = ["bun", "run", "biome", "--reporter=json"];
  const snapshot = context.read("package.json");
  if (
    elements.length !== 6 ||
    elements.some((element) => object(element)?.spread) ||
    command.some((value, index) => literal(object(elements[index])?.expression) !== value) ||
    output?.type !== "TemplateLiteral" ||
    parts.length !== 2 ||
    object(parts[0])?.cooked !== "--reporter-file=" ||
    object(parts[1])?.cooked !== "" ||
    expressions.length !== 1 ||
    object(expressions[0])?.type !== "Identifier" ||
    literal(object(elements[5])?.expression) !== "--max-diagnostics=none" ||
    !snapshot ||
    object(object(JSON.parse(snapshot))?.scripts)?.biome !== "biome check --error-on-warnings"
  )
    return false;
  // 同arrayの既知4参照だけを許可し、追加alias・push・別consumerへの流出を拒否する。
  const nodes = astNodes(fn);
  const references = nodes.filter((node) => identifierKey(node) === key);
  const freeze = nodes.find(
    (node) =>
      node.type === "CallExpression" &&
      memberOf(node.callee, "Object:1", "freeze") &&
      identifierKey(
        object(Array.isArray(node.arguments) ? node.arguments[0] : undefined)?.expression,
      ) === key,
  );
  const freezeArgs = Array.isArray(freeze?.arguments)
    ? freeze.arguments.map((arg) => object(arg)?.expression)
    : [];
  const log = nodes.find(
    (node) => node.type === "CallExpression" && memberOf(node.callee, "JSON:1", "stringify"),
  );
  const logValue = object(
    object(Array.isArray(log?.arguments) ? log.arguments[0] : undefined)?.expression,
  );
  const properties = Array.isArray(logValue?.properties) ? logValue.properties : [];
  return (
    references.length === 4 &&
    freezeArgs?.length === 1 &&
    identifierKey(freezeArgs[0]) === key &&
    properties.filter((node) => identifierKey(node) === key).length === 1 &&
    nodes.every(
      (node) =>
        node.type !== "CallExpression" ||
        !astNodes(node.callee).some((target) => identifierKey(target) === key),
    )
  );
}

export function standardBiomeToolCommands(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Set<Record<string, unknown>> {
  const result = new Set<Record<string, unknown>>();
  if (context?.name !== "scripts/runtime-bundles/unused-tool-pins.ts") return result;
  const pin = functionNamed(module, "standardBiomeToolPin"),
    tools = functionNamed(module, "standardBiomeTools");
  if (
    !pin ||
    !tools ||
    canonicalNativeUnitAstDigest(pin) !==
      "d9d214d772554d23b0c51d9dae5ad038bd6536665d246acdf07525496cf72460" ||
    canonicalNativeUnitAstDigest(tools) !==
      "7d2985e670a841690d9bdc94255068882f1070783166ad2ee686f8b6c5c32e17"
  )
    return result;
  const nativePackage = functionNamed(module, "standardBiomeNativePackage");
  if (
    !nativePackage ||
    canonicalNativeUnitAstDigest(nativePackage) !==
      "566f38f1efe9f61b318ae126a2d7cb5eb346c0c50e9c81e152f7add10717e4a0"
  )
    return result;
  const exec = importKey(module, "node:child_process", "execFileSync");
  for (const call of [...astNodes(tools), ...astNodes(nativePackage)])
    if (callArguments(call, exec)) result.add(call);
  return result;
}
