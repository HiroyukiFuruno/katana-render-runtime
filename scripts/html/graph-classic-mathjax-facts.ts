import { functionNamed } from "./graph-ast-syntax";
import { astNodes } from "./graph-child-interpreter";
import {
  CLASSIC_FACTS_AST,
  CLASSIC_FACTS_CALLER,
  classicSchemaEntriesVerified,
  factsDeclarationsVerified,
} from "./graph-classic-facts";
import { defaultImportBinding, guardedFactsRecipeVerified } from "./graph-facts-width";
import {
  bunSpawnSyncCall,
  identifierUsesAre,
  memberCallArguments,
  namedCallInitializer,
} from "./graph-facts-width-analysis";
import { nativeWidthSpawnArgumentsVerified } from "./graph-facts-width-spawn";
import type { SourceCodeContext } from "./graph-foundation";
import { object } from "./graph-foundation";
import { FACTS_CARGO_GUARD_SOURCE } from "./graph-runtime-assets";

export function classicFactsShapesVerified(module: Record<string, unknown>): boolean {
  const body = Array.isArray(module.body) ? module.body.map(object) : [];
  const declarations = body.map((node) =>
    node?.type === "ExportDeclaration" ? object(node.declaration) : node,
  );
  if (!factsDeclarationsVerified(module, CLASSIC_FACTS_AST)) return false;
  const variableNames = [
    "RUST_CLASSIC_INPUT_PATHS",
    "factPaths",
    "rangeSchema",
    "runtimeEntry",
    "vendorEntry",
    "pluginEntry",
    "zenumlEntry",
    "renderEntry",
    "manifestSchema",
    "reportSchema",
  ];
  const variables = declarations.filter((node) => node?.type === "VariableDeclaration");
  if (
    variables.length !== variableNames.length ||
    variables.some(
      (node) =>
        !Array.isArray(node?.declarations) ||
        node.declarations.length !== 1 ||
        !variableNames.includes(String(object(object(node.declarations[0])?.id)?.value)),
    )
  )
    return false;
  if (!classicSchemaEntriesVerified(module, variables)) return false;
  const effects = declarations.filter(
    (node) =>
      node &&
      ![
        "ImportDeclaration",
        "FunctionDeclaration",
        "VariableDeclaration",
        "TsTypeAliasDeclaration",
      ].includes(String(node.type)),
  );
  return effects.length === 0;
}

export function classicFactsCall(
  module: Record<string, unknown>,
  context: SourceCodeContext | undefined,
): Record<string, unknown> | undefined {
  if (context?.name !== CLASSIC_FACTS_CALLER || !classicFactsShapesVerified(module))
    return undefined;
  const justfile = context.read("Justfile");
  if (
    !justfile ||
    !guardedFactsRecipeVerified(justfile, "mermaid-classic-script-facts") ||
    context.read(FACTS_CARGO_GUARD_SOURCE) === undefined
  )
    return undefined;
  const fn = functionNamed(module, "inspectRustClassicScriptFacts");
  if (!fn) return undefined;
  const path = defaultImportBinding(module, "node:path");
  const fs = defaultImportBinding(module, "node:fs");
  const repository = namedCallInitializer(fn, "repositoryRoot", fs?.key, "realpathSync");
  const actualSource = namedCallInitializer(fn, "actualSourceRoot", fs?.key, "realpathSync");
  const child = namedCallInitializer(fn, "child", "Bun:1", "spawnSync");
  const calls = astNodes(module).filter(bunSpawnSyncCall);
  if (
    !path ||
    !fs ||
    !repository ||
    !actualSource ||
    !child ||
    repository.index !== 0 ||
    actualSource.index !== 1 ||
    child.index !== 3 ||
    calls.length !== 1 ||
    calls[0] !== child.call ||
    !nativeWidthSpawnArgumentsVerified(
      child.call,
      repository,
      actualSource,
      "mermaid-classic-script-facts",
    )
  )
    return undefined;
  const allowed = (
    binding: string,
    imported: Record<string, unknown>,
    methods: readonly string[],
  ) => {
    const objects = astNodes(module)
      .flatMap((node) => {
        const callee = object(node.callee);
        return memberCallArguments(node, binding, String(object(callee?.property)?.value)) &&
          methods.includes(String(object(callee?.property)?.value))
          ? [object(callee?.object)]
          : [];
      })
      .filter((node): node is Record<string, unknown> => node !== undefined);
    return identifierUsesAre(module, binding, [imported, ...objects]);
  };
  if (
    !allowed(path.key, path.local, ["resolve", "join"]) ||
    !allowed(fs.key, fs.local, ["realpathSync", "lstatSync", "readFileSync"]) ||
    !identifierUsesAre(module, "Bun:1", [child.memberObject]) ||
    astNodes(module).some(
      (node) =>
        node.type === "Identifier" &&
        ["Reflect", "globalThis", "global", "window", "self"].includes(String(node.value)),
    )
  )
    return undefined;
  return child.call;
}

export const MATHJAX_FACTS_CALLER = "scripts/runtime-bundles/runtime-unused-mathjax.ts";

export const MATHJAX_FACTS_AST = {
  MATHJAX_RUST_FACTS_SCHEMA: "a603a05d5530071950bdd17700f8f9571c59ec09022c0c504cf7911a8e477a10",
  MATHJAX_RUST_FACT_IDS: "df56d3699a8db1732c9f1e8c741bc5a521cc865880e37d90b7f55500ee45665c",
  MATHJAX_RUST_FACT_PATHS: "a3c4ce80f8b89bb031fa984a32313c29cbe7381332fa2fe28f0f226e5a8370db",
  MATHJAX_RUST_INPUT_PATHS: "2073234d2df9dc0850ef311aff4a6065f9fab0830da28d8c3f33013dc439c0f3",
  rustFactRangeSchema: "1fab1e7e72ee9daba05111c8f8e2d7e65d7f618703261af7816fa65f8f595192",
  mathJaxRustFactsSchema: "59848a48a6d7309a47c78e8077472d65307cd604f4d7fbbad1e14c5ffc791ed6",
  validateMathJaxRustFacts: "5a4908836b4b7cc3137e3aacfa5fd79a52ca4fe20c281b60d6b6670096eabfb7",
  validateMathJaxRustFactRange: "68d6a7e42d70fdb78d7f703eaa0796217b6a41f2e8258c0f379f1ab0436eb1ce",
  parseMathJaxRustFactsOutput: "eb1c1d482ad062557db51596807cc13c1802818987c1e6b526c07a72a3c4bfec",
  inspectMathJaxRustFacts: "74e0bda24cf1301b2095e8278c1851180b2edd7aee709f61d4d2bfced16d339e",
  safeRelative: "a13a33316a5eac5fd7a1fabe62d02911f117688e460a65a6fe6469762f3d5e03",
  readSource: "e90b6e2f1699171640220d66e1237ed827a1dd443a200ad90e58ebc63673f3a3",
  readMathJaxOwnedAuditEvidence: "029960f4ab929dd954368b63f5a73078fec954c1a16dd5cd1eb038cbdddde95f",
} as const;
