import { functionNamed, importKey } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import { factsDeclarationsVerified } from "./graph-classic-facts";
import { bunSpawnSyncCall, namedCallInitializer } from "./graph-facts-width-analysis";
import { nativeWidthSpawnArgumentsVerified } from "./graph-facts-width-spawn";
import type { SourceCodeContext } from "./graph-foundation";
import { literal, object } from "./graph-foundation";
import {
  FACTS_BUILD_COMMAND,
  FACTS_JUST_DEFINITIONS,
  FACTS_RECIPE_MODES,
} from "./graph-runtime-assets";
import { identifierKey } from "./graph-shell-process";
import { justRecipes } from "./graph-source-code";

export function guardedFactsRecipeVerified(
  source: string,
  recipe: keyof typeof FACTS_RECIPE_MODES,
): boolean {
  const lines = source.split(/\r?\n/u);
  const settings = lines.filter((line) => /^\s*set\s+shell(?:\s|:|=)/u.test(line));
  if (settings.length !== 1 || settings[0] !== FACTS_JUST_DEFINITIONS[0]) return false;
  const names = ["REPO_ROOT", "RTK", "RTK_PROXY_CMD", "CARGO", "CARGO_BUILD"] as const;
  for (const [index, name] of names.entries()) {
    const definitions = lines.filter((line) =>
      new RegExp(`^(?:export\\s+)?${name}\\b`, "u").test(line),
    );
    if (definitions.length !== 1 || definitions[0] !== FACTS_JUST_DEFINITIONS[index + 1])
      return false;
  }
  const headers = lines.filter(
    (line) => line.startsWith(`${recipe} `) || line.startsWith(`${recipe}:`),
  );
  const commands = (justRecipes(source).get(recipe) ?? "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const mode = FACTS_RECIPE_MODES[recipe];
  const host = justRecipes(source);
  const hostCommands = (host.get("rust-facts-host-build") ?? "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const metadataCommands = (host.get("rust-facts-host-metadata") ?? "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const hostHeaders = lines.filter((line) =>
    /^rust-facts-host-(?:build|metadata)(?: |:)/u.test(line),
  );
  return (
    headers.length === 1 &&
    headers[0] ===
      `${recipe} root=REPO_ROOT${recipe === "mathjax-consumer-facts" ? "" : " source_root=REPO_ROOT"}:` &&
    hostHeaders.length === 2 &&
    hostHeaders.includes("rust-facts-host-build root=REPO_ROOT:") &&
    hostHeaders.includes("rust-facts-host-metadata root=REPO_ROOT:") &&
    hostCommands.length === 1 &&
    hostCommands[0] === FACTS_BUILD_COMMAND &&
    metadataCommands.length === 1 &&
    metadataCommands[0] ===
      '@CARGO_TARGET_DIR={{quote(root + "/target")}} {{CARGO}} metadata --locked --format-version 1' &&
    commands.length === 1 &&
    commands[0] ===
      `@CARGO_TARGET_DIR={{quote(root + "/target")}} bun {{quote(root + "/scripts/runtime-bundles/runtime-rust-facts-host.ts")}} run {{quote(root)}} ${mode} ${recipe === "mathjax-consumer-facts" ? "{{quote(root)}}" : "{{quote(source_root)}}"} {{quote(root + "/tmp/quality/rust-facts-host/current/receipt.json")}}`
  );
}

export const NATIVE_WIDTH_HASH_CALLER =
  "scripts/runtime-bundles/runtime-unused-native-width-hash.ts";

export const NATIVE_WIDTH_CONSUMER_AST = {
  readNativeWidthPhysicalInputs: "40e1e85daf01047b426729d6ac8806afb14f617f5789929c756eee9f7de9306e",
  requireSourceSubset: "abe613fc9fba49248ca4e10032fa6ad3087ce85e9bf661c44795cb7ef3b93ccf",
  assertStablePhysicalInputs: "c2610c33fdfc7380a65aeb44cfadf19af1c193fd86cc5b6bef76919e690498a5",
  validateNativeWidthHashFacts: "fc55ae82042fc306cecb5b8e0499313415b97919645ea54422637b37123f7ddc",
  parseNativeWidthHashFactsOutput:
    "93fb8ae9308e22324620741fb915b5e8e81be83e075c85cae457147959a2d16a",
  inspectNativeWidthConsumerFacts:
    "0d86e57bc151ae8f9e4da0f2623a5093505724ee2e1010c6fda46fb4f8d4ee74",
} as const;

export function nativeWidthConsumerFactsVerified(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): boolean {
  if (context?.name !== NATIVE_WIDTH_HASH_CALLER) return false;
  if (!factsDeclarationsVerified(module, NATIVE_WIDTH_CONSUMER_AST)) return false;
  const fn = functionNamed(module, "inspectNativeWidthConsumerFacts");
  if (!fn) return false;
  const path = defaultImportBinding(module, "node:path");
  const fs = defaultImportBinding(module, "node:fs");
  const repository = namedCallInitializer(fn, "repositoryRoot", path?.key, "resolve");
  const actualSource = namedCallInitializer(fn, "actualSourceRoot", fs?.key, "realpathSync");
  const child = namedCallInitializer(fn, "child", "Bun:1", "spawnSync");
  const calls = astNodes(fn).filter(bunSpawnSyncCall);
  const classicReader = importKey(module, "./runtime-unused-rust-classic", "physicalInputs");
  const nativeReader = identifierKey(
    functionNamed(module, "readNativeWidthPhysicalInputs")?.identifier,
  );
  const physicalCalls = (key: string | undefined) =>
    key
      ? astNodes(fn).filter(
          (node) => node.type === "CallExpression" && identifierKey(node.callee) === key,
        )
      : [];
  const classicReads = physicalCalls(classicReader);
  const nativeReads = physicalCalls(nativeReader);
  const justfile = context.read("Justfile");
  return (
    !!fn &&
    !!path &&
    !!fs &&
    !!repository &&
    !!actualSource &&
    !!child &&
    repository.index === 0 &&
    actualSource.index === 1 &&
    calls.length === 1 &&
    calls[0] === child.call &&
    nativeWidthSpawnArgumentsVerified(
      child.call,
      repository,
      actualSource,
      "native-width-classic-facts",
    ) &&
    classicReads.length === 2 &&
    nativeReads.length === 2 &&
    !!justfile &&
    guardedFactsRecipeVerified(justfile, "native-width-classic-facts") &&
    !!importKey(module, "./runtime-unused-rust-classic", "validateOutput") &&
    !!functionNamed(module, "validateNativeWidthHashFacts")
  );
}

export function nativeWidthConsumerFactsCall(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Record<string, unknown> | undefined {
  if (!nativeWidthConsumerFactsVerified(module, context)) return undefined;
  const fn = functionNamed(module, "inspectNativeWidthConsumerFacts");
  if (!fn) return undefined;
  const fs = defaultImportBinding(module, "node:fs");
  const child = namedCallInitializer(fn, "child", "Bun:1", "spawnSync");
  const calls = fn ? astNodes(fn).filter(bunSpawnSyncCall) : [];
  return fs && child && calls.length === 1 && child.call === calls[0] ? child.call : undefined;
}

export function defaultImportBinding(
  module: Record<string, unknown>,
  source: string,
): { key: string; local: Record<string, unknown> } | undefined {
  const imports = (Array.isArray(module.body) ? module.body : [])
    .map(object)
    .filter(
      (node) =>
        node?.type === "ImportDeclaration" && !node.typeOnly && literal(node.source) === source,
    );
  if (imports.length !== 1) return undefined;
  const specifiers = Array.isArray(imports[0]?.specifiers) ? imports[0]?.specifiers : [];
  const defaults = specifiers.map(object).filter((node) => node?.type === "ImportDefaultSpecifier");
  const local = object(defaults[0]?.local);
  const key = identifierKey(local);
  return defaults.length === 1 && local && key ? { key, local } : undefined;
}
