import { normalizeClassicFactsTestCommands } from "../html/harness-contract-graph";
import { reviewedRuntimeAssetTestCommandsWithoutClassic } from "./owned-asset-drawio";
import {
  removeClassicGenerationEvidenceCommands,
  restoreReviewedBrowserContractProcess,
} from "./owned-asset-normalization";
import {
  HOST_EVIDENCE_PRECONDITIONS,
  HOST_EVIDENCE_TEST_COMMAND,
  SVG_ENGINE_PROVENANCE_TEST_COMMAND,
} from "./owned-asset-paths";
import {
  normalizeMovedRuntimeAssetCommands,
  unconditionalRecipeCommands,
} from "./owned-asset-pipeline";
import {
  reviewedRuntimeAssetCommands,
  runtimeUnusedRecipeBody,
  unusedRegressionRecipeVerified,
} from "./owned-asset-recipes";
import type { ContractContext } from "./owned-context";
import { playwrightMacosInputsVerified } from "./owned-playwright-inputs";
import {
  PLAYWRIGHT_MACOS_CONFIG,
  PLAYWRIGHT_MACOS_PRODUCER_TEST,
  PLAYWRIGHT_MACOS_RECIPE,
  PLAYWRIGHT_MACOS_RUN_DEFINITION,
  PLAYWRIGHT_RECIPE,
} from "./owned-playwright-paths";
import { playwrightMacosWorkflowRegistered } from "./owned-playwright-routes";
import { canonicalBunTestLine } from "./owned-unit-commands";

export function reviewedSplitRuntimeAssetTestCommands(
  context: ContractContext,
): string[] | undefined {
  return runtimeAssetTestCommands(context);
}

export function runtimeAssetTestCommands(context: ContractContext): string[] | undefined {
  const commands = reviewedRuntimeAssetCommands(context);
  if (commands === undefined) return undefined;
  const provenanceCommands = commands.filter((line) => line === SVG_ENGINE_PROVENANCE_TEST_COMMAND);
  if (provenanceCommands.length !== 1) return undefined;
  const reviewedCommands = commands.filter((line) => line !== SVG_ENGINE_PROVENANCE_TEST_COMMAND);
  const withoutMacos = removeVerifiedMacosBrowserCommand(context, reviewedCommands);
  if (!withoutMacos) return undefined;
  const unused = unconditionalRecipeCommands(runtimeUnusedRecipeBody(context));
  if (!unusedRegressionRecipeVerified(context)) return undefined;
  const reviewed = reviewedRuntimeAssetTestCommands(withoutMacos);
  if (!reviewed) return undefined;
  return [SVG_ENGINE_PROVENANCE_TEST_COMMAND, ...reviewed, ...unused];
}

function removeVerifiedMacosBrowserCommand(
  context: ContractContext,
  lines: string[],
): string[] | undefined {
  const command = `just ${PLAYWRIGHT_MACOS_RECIPE}`;
  const indexes = lines.flatMap((line, index) => (line === command ? [index] : []));
  if (indexes.length === 0) {
    return context.recipes.has(PLAYWRIGHT_MACOS_RECIPE) ||
      context.visible.has(PLAYWRIGHT_MACOS_CONFIG) ||
      context.visible.has(PLAYWRIGHT_MACOS_PRODUCER_TEST)
      ? undefined
      : lines;
  }
  const index = indexes[0];
  if (
    indexes.length !== 1 ||
    index === undefined ||
    lines[index + 1] !== `just ${PLAYWRIGHT_RECIPE}` ||
    !macosBrowserCommandInputsVerified(context)
  ) {
    return undefined;
  }
  return lines.filter((_, position) => position !== index);
}

function macosBrowserCommandInputsVerified(context: ContractContext): boolean {
  try {
    return (
      playwrightMacosInputsVerified(context) &&
      context.read("Justfile").includes(PLAYWRIGHT_MACOS_RUN_DEFINITION) &&
      context.recipes.get(PLAYWRIGHT_MACOS_RECIPE)?.trim() === "{{MACOS_BROWSER_CONTRACT_RUN}}" &&
      playwrightMacosWorkflowRegistered(context)
    );
  } catch {
    return false;
  }
}

function reviewedRuntimeAssetTestCommands(
  lines: string[],
  appendedCommands: string[] = [],
): string[] | undefined {
  const withoutClassicEvidence = removeClassicGenerationEvidenceCommands(lines);
  if (!withoutClassicEvidence) return undefined;
  const normalizedOrder = normalizeMovedRuntimeAssetCommands(withoutClassicEvidence);
  if (!normalizedOrder) return undefined;
  const prepared = restoreReviewedBrowserContractProcess(normalizedOrder);
  if (!prepared) return undefined;
  if (
    prepared[0] === HOST_EVIDENCE_PRECONDITIONS[0] &&
    prepared[1] === HOST_EVIDENCE_PRECONDITIONS[1]
  )
    prepared.splice(0, 2);
  if (prepared[0] === HOST_EVIDENCE_TEST_COMMAND) prepared.shift();
  const canonical: string[] = [];
  for (const line of prepared) {
    const normalizedLine = canonicalBunTestLine(line);
    if (normalizedLine === undefined) return undefined;
    canonical.push(normalizedLine);
  }
  const normalized = normalizeClassicFactsTestCommands([...canonical, ...appendedCommands]);
  return normalized ? reviewedRuntimeAssetTestCommandsWithoutClassic(normalized) : undefined;
}
