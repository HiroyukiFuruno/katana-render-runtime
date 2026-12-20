import { version as swcVersion } from "@swc/core";
import { functionNamed, memberOf } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import type { SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import { HTML_NATIVE_MANIFEST, HTML_NATIVE_MEMBER } from "./graph-mathjax-native";
import {
  HTML_NATIVE_CONSUMERS,
  nativeExampleArguments,
  nativeExampleEntrypoint,
  nativeParameterKey,
} from "./graph-native-consumers";
import { nativeFeatureEnvironment } from "./graph-native-features";
import { sourceDigest } from "./graph-native-unit";
import type { ProcessBinding } from "./graph-shell-process";
import { identifierKey, processMethod, processMethods } from "./graph-shell-process";

export function nativeCargoEntrypoint(
  read: SourceCodeContext["read"],
  entrypoint: string,
): boolean {
  try {
    const root = object(Bun.TOML.parse(read("Cargo.toml") ?? ""));
    const workspace = object(root?.workspace);
    if (!Array.isArray(workspace?.members) || !workspace.members.includes(HTML_NATIVE_MEMBER))
      return false;
    if (
      Array.isArray(workspace.exclude) &&
      workspace.exclude.some(
        (name) => typeof name === "string" && new Bun.Glob(name).match(HTML_NATIVE_MEMBER),
      )
    )
      return false;
    const manifest = object(Bun.TOML.parse(read(HTML_NATIVE_MANIFEST) ?? ""));
    const packageOptions = object(manifest?.package);
    if (packageOptions?.name !== "katana-render-runtime") return false;
    if (entrypoint === "src/lib.rs") {
      const library = object(manifest?.lib);
      return (
        (library !== undefined || packageOptions.autolib !== false) &&
        (library?.path ?? "src/lib.rs") === entrypoint &&
        (library?.name ?? "katana_render_runtime") === "katana_render_runtime"
      );
    }
    return nativeExampleEntrypoint(manifest, packageOptions, entrypoint);
  } catch {
    return false;
  }
}

export function nativeConsumerCall(
  module: Record<string, unknown>,
  source: string,
  processes: Map<string, ProcessBinding>,
  context?: SourceCodeContext,
): { calls: Set<Record<string, unknown>>; entrypoint: string } | undefined {
  const descriptor = HTML_NATIVE_CONSUMERS.find((entry) => entry.caller === context?.name);
  if (!descriptor || !context) return undefined;
  const functionNames = [descriptor.function, ...(descriptor.additionalFunctions ?? [])];
  const topLevel = Array.isArray(module.body) ? module.body : [];
  const declaredNames = topLevel
    .map((value) => {
      const node = object(value);
      return node?.type === "ExportDeclaration" ? object(node.declaration) : node;
    })
    .filter(
      (node) =>
        node?.type === "FunctionDeclaration" &&
        functionNames.includes(String(object(node.identifier)?.value)),
    );
  const functions = functionNames.map((name) => functionNamed(module, name));
  const callsByFunction = functions.map((fn) =>
    astNodes(fn).filter(
      (node) =>
        node.type === "CallExpression" &&
        processMethod(object(node.callee), processes)?.api === "bun" &&
        processMethods.includes(processMethod(object(node.callee), processes)?.method ?? ""),
    ),
  );
  const moduleCalls = astNodes(module).filter(
    (node) =>
      node.type === "CallExpression" &&
      processMethod(object(node.callee), processes)?.api === "bun" &&
      processMethods.includes(processMethod(object(node.callee), processes)?.method ?? ""),
  );
  if (
    declaredNames.length !== functionNames.length ||
    functions.some((fn) => !fn) ||
    callsByFunction.some((calls) => calls.length !== 1) ||
    moduleCalls.length !== functionNames.length
  )
    return undefined;
  const calls = callsByFunction.map((items) => items[0]);
  const valid =
    descriptor.sourceSha256 === undefined
      ? calls.every((call, index) =>
          nativeConsumerCallValid(
            module,
            functions[index],
            call,
            descriptor.selector,
            functionNames.length > 1,
            functionNames[index] === "captureKrrCatalogCondition",
          ),
        )
      : sourceDigest(source.replaceAll("\r\n", "\n")) === descriptor.sourceSha256;
  const entrypoint = `${HTML_NATIVE_MEMBER}/${descriptor.entrypoint}`;
  const producer = `${HTML_NATIVE_MEMBER}/${descriptor.producer}`;
  const producerSource = context.read(producer);
  if (
    !valid ||
    !nativeCargoEntrypoint(context.read, descriptor.entrypoint) ||
    context.read(entrypoint) === undefined ||
    producerSource === undefined
  )
    return undefined;
  // このrecordは期待producerのsource登録であり、選択binaryやruntime guardの検証ではない。
  context.onNativeConsumerBinding?.({
    proofKind: "source-ownership-classification",
    artifactVerified: false,
    executionVerified: false,
    caller: context.name,
    callerSourceSha256: sourceDigest(source),
    function: descriptor.function,
    argvClass: descriptor.argvClass,
    swcVersion,
    manifest: HTML_NATIVE_MANIFEST,
    entrypoint,
    expectedProducerSources: [{ path: producer, sourceSha256: sourceDigest(producerSource) }],
  });
  return {
    calls: new Set(calls.filter((call): call is Record<string, unknown> => call !== undefined)),
    entrypoint,
  };
}

export function nativeConsumerCallValid(
  module: Record<string, unknown>,
  fn: Record<string, unknown> | undefined,
  call: Record<string, unknown> | undefined,
  selector: string | undefined,
  checkFeatureEnvironment: boolean,
  catalog: boolean,
): boolean {
  if (!fn || !call || !memberOf(object(call.callee), "Bun:1", "spawnSync")) return false;
  const args = Array.isArray(call.arguments) ? call.arguments : [];
  const array = object(object(args[0])?.expression);
  const elements =
    array?.type === "ArrayExpression" && Array.isArray(array.elements) ? array.elements : [];
  if (args.some((arg) => object(arg)?.spread) || ![1, 2].includes(args.length)) return false;
  if (!selector) return nativeExampleArguments(elements, fn);
  const argvValid =
    nativeParameterKey(fn, 0) !== undefined &&
    elements.length === 3 &&
    elements.every((element) => !object(element)?.spread) &&
    identifierKey(object(elements[0])?.expression) === nativeParameterKey(fn, 0) &&
    literal(object(elements[1])?.expression) === selector &&
    literal(object(elements[2])?.expression) === "--nocapture";
  return (
    argvValid && (!checkFeatureEnvironment || nativeFeatureEnvironment(module, fn, call, catalog))
  );
}
