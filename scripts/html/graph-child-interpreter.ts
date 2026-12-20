import {
  externalDataCommand,
  gitFilesDataSpread,
  justCommandChildCode,
  literalChildSource,
  ownRuntime,
  playwrightTestRunnerInputs,
  relativeChildCode,
  runtimeBundleMetadataProbe,
  shellChildCode,
} from "./graph-child-process";
import { literal, object, staticString } from "./graph-foundation";
import { evalChildCode, externalCommand } from "./graph-rtk-process";
import { commandCode } from "./graph-shell-process";
import type { ResolvedStaticBindings } from "./graph-static-bindings";

export function childCode(
  first: unknown,
  bindings: Set<string>,
  staticBindings: ResolvedStaticBindings,
): string[] {
  const array = object(first);
  if (array?.type !== "ArrayExpression") {
    return shellChildCode(literal(first));
  }
  const elements = Array.isArray(array.elements) ? array.elements : [];
  const words = elements.map(
    (element) => staticString(object(element)?.expression, staticBindings.strings) ?? "",
  );
  const justCommand = justCommandChildCode(elements, words, bindings, staticBindings);
  if (justCommand) return justCommand;
  return interpreterArrayChildCode(elements, words, bindings, staticBindings);
}

export function interpreterArrayChildCode(
  elements: unknown[],
  words: string[],
  bindings: Set<string>,
  staticBindings: ResolvedStaticBindings,
): string[] {
  if (ownRuntime(object(elements[0])?.expression)) words[0] = "bun";
  if (!words[0] || object(elements[0])?.spread) return ["!unresolved-executable"];
  if (runtimeBundleMetadataProbe(words, elements)) return [];
  if (words[0] === "node" && /^node_modules\/.+\/moon\.js$/u.test(words[1] ?? ""))
    return ["!unresolved-executable"];
  const relative = relativeChildCode(elements, words, bindings, staticBindings);
  if (relative) return [`!execute-local:${relative}`];
  const child = literalChildSource(elements, words);
  if (child) return [`!execute:${child}`];
  if (gitFilesDataSpread(elements) || externalDataCommand(words, elements)) return [];
  if (elements.some((element) => object(element)?.spread)) return ["!unresolved-executable"];
  if (externalCommand(words, elements)) return [];
  return interpreterChildCode(elements, words);
}

export function interpreterChildCode(elements: unknown[], words: string[]): string[] {
  if (!["bun", "node", "python", "python3", "bash", "sh"].includes(words[0] ?? ""))
    return ["!unresolved-executable"];
  if (words.length === 2 && words[0] === "node" && words[1] === "--version") return [];
  if (words[1] === "-e") return evalChildCode(elements, words);
  if (!words[1]) return ["!unresolved-executable"];
  const playwrightInputs = playwrightTestRunnerInputs(words);
  if (playwrightInputs) return playwrightInputs;
  if (words[1] === "node_modules/playwright/cli.js") return ["!unresolved-executable"];
  if (["run", "test"].includes(words[1]) && !words[2]) return ["!unresolved-executable"];
  if (words[1].startsWith("-")) return ["!unresolved-executable"];
  if (!["run", "test"].includes(words[1])) return [`!execute:${words[1]}`];
  const childNames = commandCode(words, {});
  return childNames.map((name) => `!execute:${name}`);
}

export function execFileCode(
  args: unknown[],
  bindings: Set<string>,
  staticBindings: ResolvedStaticBindings,
): string[] {
  const first = object(args[0])?.expression;
  const executable = ownRuntime(first) ? { type: "StringLiteral", value: "bun" } : first;
  if (literal(executable) === undefined) return ["!unresolved-executable"];
  const argumentsArray = object(object(args[1])?.expression);
  if (argumentsArray?.type !== "ArrayExpression") {
    return ["bun", "node", "python", "python3", "bash", "sh"].includes(literal(executable) ?? "")
      ? ["!unresolved-executable"]
      : ["git", "magick", "uvx"].includes(literal(executable) ?? "")
        ? []
        : ["!unresolved-executable"];
  }
  const elements = Array.isArray(argumentsArray.elements) ? argumentsArray.elements : [];
  return childCode(
    { type: "ArrayExpression", elements: [{ expression: executable }, ...elements] },
    bindings,
    staticBindings,
  );
}

export interface DomainProcessRoute {
  nativeBinary?: string;
  unitBinary?: string;
  unitProgramCall?: Record<string, unknown>;
  chromeFontIdentityProbeCall?: Record<string, unknown>;
  observerRequest?: string;
  collector?: string;
  nativeWidthCall?: Record<string, unknown>;
  nativeWidthConsumerCall?: Record<string, unknown>;
  classicFactsCall?: Record<string, unknown>;
  mathjaxFactsCall?: Record<string, unknown>;
  nativeFrameCall?: Record<string, unknown>;
}

export function visitAstChildren(
  node: Record<string, unknown>,
  visit: (
    value: unknown,
    parent?: Record<string, unknown>,
    grandparent?: Record<string, unknown>,
  ) => void,
  parent?: Record<string, unknown>,
  grandparent?: Record<string, unknown>,
): void {
  for (const key in node) {
    if (!Object.hasOwn(node, key)) continue;
    const child = node[key];
    if (child !== null && typeof child === "object") visit(child, parent, grandparent);
  }
}

export const moduleAstNodes = new WeakMap<object, readonly Record<string, unknown>[]>();

export function astNodes(value: unknown): readonly Record<string, unknown>[] {
  const root = object(value);
  // WHY: 同じ構文木をローカルとCIの経路検査で参照する間だけ、全ノードの走査結果を再利用する。
  const module = root?.type === "Module" || root?.type === "Script" ? root : undefined;
  const cached = module && moduleAstNodes.get(module);
  if (cached) return cached;
  const nodes: Record<string, unknown>[] = [];
  const visit = (value: unknown): void => {
    if (Array.isArray(value)) {
      for (const child of value) visit(child);
      return;
    }
    const node = object(value);
    if (!node) return;
    nodes.push(node);
    visitAstChildren(node, visit);
  };
  visit(value);
  if (module) moduleAstNodes.set(module, nodes);
  return nodes;
}

export interface SourceSyntaxNode {
  node: Record<string, unknown>;
  parent: Record<string, unknown> | undefined;
  grandparent: Record<string, unknown> | undefined;
}

export const sourceSyntaxNodes = new WeakMap<object, readonly SourceSyntaxNode[]>();

export const sourceSyntaxTypes = new Set([
  "ImportDeclaration",
  "TsImportEqualsDeclaration",
  "ExportAllDeclaration",
  "ExportNamedDeclaration",
  "CallExpression",
  "Identifier",
  "MemberExpression",
]);
