import {
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_PRODUCER_RUN_RECIPE,
  RUNTIME_UNUSED_REGRESSION_TESTS,
  RUNTIME_UNUSED_VERIFY_RUN_RECIPE,
} from "../html/harness-contract-graph";
import {
  MATHJAX_UNUSED_AUDIT_SOURCE,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
  OWNED_VALIDATION_COMMAND,
  RUNTIME_ASSET_AGGREGATE_RECIPE,
  RUNTIME_ASSET_OTHER_RECIPE,
  RUNTIME_ASSET_PREFLIGHT_RECIPE,
  RUNTIME_UNUSED_REGRESSION_RECIPE,
} from "./owned-asset-paths";
import { unconditionalRecipeCommands } from "./owned-asset-pipeline";
import type { ContractContext } from "./owned-context";
import { unitCommand } from "./owned-unit-commands";

export function runtimeAssetRecipeBody(context: ContractContext): string {
  if (context.recipes.has(RUNTIME_ASSET_OTHER_RECIPE)) {
    if (
      context.visible.has(MATHJAX_UNUSED_AUDIT_SOURCE) &&
      context.recipes.get("runtime-asset-script-test")?.trim() !==
        "bun run moon exec krr:runtime-asset-script-test"
    )
      return "";
    return context.recipes.get(RUNTIME_ASSET_OTHER_RECIPE) ?? "";
  }
  return context.recipes.get("runtime-asset-script-test") ?? "";
}

export function runtimeUnusedRecipeBody(context: ContractContext): string {
  if (context.visible.has(MATHJAX_UNUSED_AUDIT_SOURCE))
    return context.recipes.get(RUNTIME_UNUSED_REGRESSION_RECIPE) ?? "";
  return (
    context.recipes.get(RUNTIME_UNUSED_REGRESSION_RECIPE) ??
    context.recipes.get("runtime-asset-script-test") ??
    ""
  );
}

export function runtimeAggregateRecipeBody(context: ContractContext): string {
  return context.recipes.get(RUNTIME_ASSET_AGGREGATE_RECIPE) ?? "";
}

function qualityLeafRecipesPresent(context: ContractContext): boolean {
  return RUNTIME_QUALITY_LEAVES.some(([id]) => context.recipes.has(`${id}-run`));
}

function qualityLeafRecipesVerified(context: ContractContext): boolean {
  return RUNTIME_QUALITY_LEAVES.every(
    ([id, test]) =>
      context.recipes.get(`${id}-run`)?.trim() ===
      `bun test --path-ignore-patterns 'tmp/**' ./${test}`,
  );
}

export function reviewedRuntimeAggregateBody(context: ContractContext): string {
  const body = runtimeAggregateRecipeBody(context)
    .trim()
    .split("\n")
    .map((line) => line.trim())
    .join("\n");
  if (!qualityLeafRecipesPresent(context)) return body;
  const expected = [
    ...RUNTIME_QUALITY_LEAVES.map(([id]) => `just ${RUNTIME_UNUSED_VERIFY_RUN_RECIPE} ${id}`),
    MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
  ].join("\n");
  return qualityLeafRecipesVerified(context) && body === expected
    ? MATHJAX_UNUSED_STANDARD_GATE_COMMAND
    : "";
}

export function reviewedRuntimeAssetCommands(context: ContractContext): string[] | undefined {
  const commands = unconditionalRecipeCommands(runtimeAssetRecipeBody(context));
  if (!qualityLeafRecipesPresent(context)) return commands;
  if (
    reviewedRuntimeAggregateBody(context) !== MATHJAX_UNUSED_STANDARD_GATE_COMMAND ||
    commands.some((line) =>
      RUNTIME_QUALITY_LEAVES.some(([, test]) => unitCommand(line).includes(`./${test}`)),
    )
  )
    return undefined;
  // 実行を分離した2件も厳格な登録確認後に従来の比較用配列へ対応させる。
  return [...commands, OWNED_VALIDATION_COMMAND];
}

export function runtimePreflightRecipeBody(context: ContractContext): string {
  return context.recipes.get(RUNTIME_ASSET_PREFLIGHT_RECIPE) ?? "";
}

export function runtimeUnusedProducerRecipeBody(context: ContractContext): string {
  return context.recipes.get(RUNTIME_UNUSED_PRODUCER_RUN_RECIPE) ?? "";
}

export function runtimeUnusedVerifyRecipeBody(context: ContractContext): string {
  return context.recipes.get(RUNTIME_UNUSED_VERIFY_RUN_RECIPE) ?? "";
}

export function unusedRegressionRecipeVerified(context: ContractContext): boolean {
  const commands = unconditionalRecipeCommands(runtimeUnusedRecipeBody(context));
  const expectedTest = `bun test --path-ignore-patterns 'tmp/**' ${RUNTIME_UNUSED_REGRESSION_TESTS.map((name) => `./${name}`).join(" ")}`;
  return commands.length === 1 && commands[0] === expectedTest;
}
