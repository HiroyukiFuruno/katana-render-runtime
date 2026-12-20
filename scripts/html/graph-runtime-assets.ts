import { version as swcVersion } from "@swc/core";
import { astNodes } from "./graph-ast-nodes";
import { functionNamed } from "./graph-ast-syntax";
import { callArguments, importKey, memberOf, parameterKey } from "./graph-ast-syntax-helpers";
import { identifierKey, literal, object, type SourceCodeContext } from "./graph-foundation";
import { CHROME_FONT_IDENTITY_PROBE, canonicalNativeUnitAstDigest } from "./graph-native-unit";
import { processBindings, processMethod } from "./graph-shell-process";
import { shellWords } from "./graph-shell-syntax";

export function chromeFontIdentityProbeCall(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Record<string, unknown> | undefined {
  const importer = context?.importer;
  if (
    context?.name !== CHROME_FONT_IDENTITY_PROBE.module ||
    !CHROME_FONT_IDENTITY_PROBE.importers.some((candidate) => candidate === importer) ||
    swcVersion !== CHROME_FONT_IDENTITY_PROBE.swcVersion
  )
    return undefined;
  const probe = functionNamed(module, CHROME_FONT_IDENTITY_PROBE.functionName);
  if (
    !probe ||
    canonicalNativeUnitAstDigest(probe, ["start", "end"]) !==
      CHROME_FONT_IDENTITY_PROBE.functionAstSha256
  )
    return undefined;
  const processes = processBindings(module);
  const calls = astNodes(probe).filter((node) => {
    if (node.type !== "CallExpression") return false;
    const method = processMethod(object(node.callee), processes);
    return method?.api === "node" && method.method === "spawnSync";
  });
  return calls.length === 1 ? calls[0] : undefined;
}

export function runtimeAssetCompressorLaunchShape(
  module: Record<string, unknown>,
  spawn: Record<string, unknown> | undefined,
  runner: Record<string, unknown>,
): boolean {
  const args = Array.isArray(spawn?.arguments) ? spawn.arguments : [];
  const command = object(object(args[0])?.expression);
  const elements = Array.isArray(command?.elements) ? command.elements : [];
  const scriptCall = object(object(elements[2])?.expression);
  const fileURLToPath = importKey(module, "node:url", "fileURLToPath");
  const url = object(callArguments(scriptCall, fileURLToPath)?.[0]);
  const urlArgs = Array.isArray(url?.arguments) ? url.arguments : [];
  const meta = object(object(urlArgs[1])?.expression);
  const options = object(object(args[1])?.expression);
  const properties = Array.isArray(options?.properties)
    ? options.properties.map(object).filter((item): item is Record<string, unknown> => !!item)
    : [];
  const option = (name: string) =>
    properties.find((item) => item.type === "KeyValueProperty" && object(item.key)?.value === name);
  const root = parameterKey(runner, 0);
  const argsParameter = parameterKey(runner, 1);
  return (
    args.length === 2 &&
    command?.type === "ArrayExpression" &&
    elements.length === 4 &&
    memberOf(object(elements[0])?.expression, "process:1", "execPath") &&
    literal(object(elements[1])?.expression) === "run" &&
    scriptCall?.type === "CallExpression" &&
    identifierKey(scriptCall.callee) === fileURLToPath &&
    url?.type === "NewExpression" &&
    object(url.callee)?.value === "URL" &&
    urlArgs.length === 2 &&
    literal(object(urlArgs[0])?.expression) === "./runtime-package-asset-compressor.ts" &&
    meta?.type === "MemberExpression" &&
    object(meta.object)?.kind === "import.meta" &&
    object(meta.property)?.value === "url" &&
    !!object(elements[3])?.spread &&
    identifierKey(object(elements[3])?.expression) === argsParameter &&
    properties.length === 3 &&
    identifierKey(option("cwd")?.value) === root &&
    literal(option("stdout")?.value) === "pipe" &&
    literal(option("stderr")?.value) === "pipe"
  );
}

export function runtimeAssetCompressorArgvVectors(
  module: Record<string, unknown>,
): string[][] | undefined {
  const runner = functionNamed(module, "runCompressorCli");
  const runnerKey = identifierKey(runner?.identifier);
  const rootKey = parameterKey(runner, 0);
  const calls = astNodes(module).filter(
    (node) => node.type === "CallExpression" && identifierKey(node.callee) === runnerKey,
  );
  if (!runnerKey || !rootKey || calls.length !== 3) return undefined;
  const vectors = calls.map((call) => {
    const args = callArguments(call, runnerKey);
    const array = object(args?.[1]);
    const elements = Array.isArray(array?.elements) ? array.elements : [];
    if (args?.length !== 2 || object(args[0])?.value !== "root" || elements.length !== 2)
      return undefined;
    const values = elements.map((item) => literal(object(item)?.expression));
    return values.every((value): value is string => typeof value === "string") ? values : undefined;
  });
  const expected = [
    ["--write", "--zenuml-only"],
    ["--zenuml-only", "--check"],
    ["--check", "--zenuml-only"],
  ];
  return vectors.every(
    (vector, index) =>
      vector !== undefined && JSON.stringify(vector) === JSON.stringify(expected[index]),
  )
    ? (vectors as string[][])
    : undefined;
}

export const CLASSIC_FACTS_TEST = "scripts/runtime-bundles/runtime-unused-rust-classic_test.ts";

export function normalizeClassicFactsTestCommands(lines: string[]): string[] | undefined {
  const testPath = `./${CLASSIC_FACTS_TEST}`;
  const matches = lines.flatMap((line, index) =>
    shellWords(line).includes(testPath) ? [index] : [],
  );
  if (matches.length === 0) return [...lines];
  if (matches.length !== 1) return undefined;
  const index = matches[0];
  if (index === undefined) return undefined;
  const line = lines[index];
  if (!line) return undefined;
  const words = shellWords(line);
  if (
    words[0] !== "bun" ||
    words[1] !== "test" ||
    words[2] !== "--path-ignore-patterns" ||
    words[3] !== "tmp/**" ||
    words[4] !== "./scripts/runtime-bundles/runtime-fragment-loader_test.ts" ||
    words.at(-1) !== testPath ||
    words.at(-2) !== "./scripts/runtime-bundles/runtime-unused-native-width-hash_test.ts" ||
    words.filter((word) => word === testPath).length !== 1 ||
    line.split(testPath).length !== 2
  )
    return undefined;
  const normalized = [...lines];
  normalized[index] = line.replace(` ${testPath}`, "");
  return normalized[index] === line ? undefined : normalized;
}

export const FACTS_CARGO_GUARD_SOURCE = "scripts/build/cargo_capacity_guard.py";

export const FACTS_JUST_DEFINITIONS = [
  'set shell := ["bash", "-uc"]',
  "REPO_ROOT := justfile_directory()",
  'RTK := env_var_or_default("RTK", `command -v rtk 2> /dev/null || true`)',
  'RTK_PROXY_CMD := if RTK == "" { "" } else { RTK + " proxy " }',
  'export CARGO := env_var_or_default("CARGO", RTK_PROXY_CMD + "cargo")',
  'CARGO_BUILD := "python3 " + quote(REPO_ROOT + "/scripts/build/cargo_capacity_guard.py") + " --retain-build-profile debug -- " + CARGO',
] as const;

export const FACTS_BUILD_COMMAND =
  '@CARGO_TARGET_DIR={{quote(root + "/target")}} {{CARGO_BUILD}} build --locked -p kdr-linter --bin mathjax_consumer_facts';

export const FACTS_RECIPE_MODES = {
  "native-width-hash-facts": "native-width",
  "native-width-classic-facts": "native-width-classic",
  "mermaid-classic-script-facts": "classic",
  "mathjax-consumer-facts": "mathjax",
} as const;
