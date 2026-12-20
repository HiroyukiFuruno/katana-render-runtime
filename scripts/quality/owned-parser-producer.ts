import { parseSync, version as swcVersion } from "@swc/core";
import { REVIEWED_SWC_VERSION } from "../html/harness-contract-graph";
import { reviewedSplitRuntimeAssetTestCommands } from "./owned-asset-commands";
import { unconditionalRecipeCommands } from "./owned-asset-pipeline";
import { runtimeAssetRecipeBody } from "./owned-asset-recipes";
import { add, type ContractContext, type TypeScope } from "./owned-context";
import {
  PARSER_BODY_CHECK_RECIPE,
  PARSER_BODY_PRODUCER,
  PARSER_BODY_TEST,
  PARSER_BODY_TEST_RECIPE,
  PARSER_CHECK_RECIPE_SHA256,
  PARSER_TEST_RECIPE_SHA256,
} from "./owned-playwright-paths";
import { sha } from "./owned-source-safety";
import { safeFile } from "./owned-type-projects";
import { unitCommand } from "./owned-unit-commands";

export function parserBindingPathsSafe(context: ContractContext, paths: string[]): boolean {
  let inputsSafe = true;
  for (const name of paths) {
    if (!context.visible.has(name)) {
      inputsSafe = false;
      add(context, "parser-body-onload-input-missing", name);
    } else if (!context.tracked.has(name)) {
      inputsSafe = false;
      add(context, "untracked-authority", name);
    }
    try {
      safeFile(context.root, name);
    } catch (error) {
      inputsSafe = false;
      add(
        context,
        "unsafe-or-missing-source",
        name,
        error instanceof Error ? error.message : String(error),
      );
    }
  }
  return inputsSafe;
}

export function parserBindingContents(
  context: ContractContext,
  paths: string[],
): Map<string, string> {
  return new Map(
    paths.map((name) => {
      try {
        return [name, context.read(name)];
      } catch {
        return [name, ""];
      }
    }),
  );
}

export function parserProducerVerified(content: Map<string, string>, inputsSafe: boolean): boolean {
  const producer = content.get(PARSER_BODY_PRODUCER) ?? "";
  const producerRequirements = [
    "export const parserBodyOnloadDirectory =",
    '"crates/katana-render-runtime/src/renderer/backends/html_runtime"',
    "transformSync(canonical, {",
    'target: "es2024"',
    "isModule: false",
    "sourceMaps: false",
    "minify: false",
    '"biome"',
    '"format"',
    '"--stdin-file-path"',
    'if (generated !== expected) throw new Error("Parser body-onload generated runtime is stale")',
    'process.argv[2] !== "--check"',
  ];
  if (
    !inputsSafe ||
    !producerRequirements.every((fragment) => producer.includes(fragment)) ||
    content.get(PARSER_BODY_TEST)?.includes('from "./parser-body-onload-generation"') !== true ||
    content.get(PARSER_BODY_TEST)?.includes("checkParserBodyOnloadFiles(root)") !== true
  )
    return false;
  return parserProducerAstSupported(producer);
}

// 実 producer のレビュー済み形状だけを受け入れ、未知の実行辺は推論しない。
// 更新時は producer のレビューと実生成回帰を先に行い、自動で基準を更新しない。
const PARSER_PRODUCER_AST_SHA256 =
  "0b5842612fbaf3e92e09748da33fa5d10ff74e67442de5e49761ffe86fb8474d";

function parserProducerAstSupported(source: string): boolean {
  if (swcVersion !== REVIEWED_SWC_VERSION) return false;
  try {
    const ast = parseSync(source, { syntax: "typescript", tsx: true });
    const normalized = JSON.stringify(ast, (key: string, value: unknown) =>
      ["span", "ctxt", "bodyCtxt", "raw"].includes(key) ? undefined : value,
    );
    return sha(normalized) === PARSER_PRODUCER_AST_SHA256;
  } catch {
    return false;
  }
}

export function typeScopeHas(types: TypeScope[], name: string, files: string[]): boolean {
  const scope = types.find((item) => item.name === name);
  return files.every((file) => scope?.files.has(file) === true);
}

export function parserRecipeHas(
  context: ContractContext,
  recipe: string,
  expected: string[],
): boolean {
  const lines = unconditionalRecipeCommands(
    recipe === PARSER_BODY_TEST_RECIPE
      ? runtimeAssetRecipeBody(context)
      : (context.recipes.get(recipe) ?? ""),
  );
  const expectedDigest =
    recipe === PARSER_BODY_CHECK_RECIPE
      ? PARSER_CHECK_RECIPE_SHA256
      : recipe === PARSER_BODY_TEST_RECIPE
        ? PARSER_TEST_RECIPE_SHA256
        : "";
  const digestMatches =
    recipe === PARSER_BODY_TEST_RECIPE
      ? reviewedSplitRuntimeAssetTestCommands(context) !== undefined
      : sha(lines.join("\n")) === expectedDigest;
  return (
    expectedDigest.length > 0 &&
    digestMatches &&
    lines.some((line) => unitCommand(line).join("\0") === expected.join("\0"))
  );
}
