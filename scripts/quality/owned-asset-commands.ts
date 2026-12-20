import { normalizeClassicFactsTestCommands } from "../html/harness-contract-graph";
import { reviewedRuntimeAssetTestCommandsWithoutClassic } from "./owned-asset-drawio";
import {
  movedRuntimeAssetCommandIndexes,
  removeClassicGenerationEvidenceCommands,
  restoreReviewedBrowserContractProcess,
  uniqueCommandIndex,
} from "./owned-asset-normalization";
import {
  CLASSIC_GENERATION_EVIDENCE_CONSUMER,
  HOST_EVIDENCE_PRECONDITIONS,
  HOST_EVIDENCE_TEST_COMMAND,
  OWNED_VALIDATION_COMMAND,
  RUNTIME_ASSET_TEST_MARKER,
  SVG_ENGINE_PROVENANCE_TEST_COMMAND,
} from "./owned-asset-paths";
import { reviewedRuntimeAssetCommands, runtimeUnusedRecipeBody } from "./owned-asset-recipes";
import type { ContractContext } from "./owned-context";
import { unusedRegressionRecipeVerified } from "./owned-host-evidence";
import { MOON_CACHE_OWNER_COMMAND } from "./owned-input-paths";
import { playwrightMacosInputsVerified } from "./owned-playwright-geometry";
import {
  PLAYWRIGHT_MACOS_CONFIG,
  PLAYWRIGHT_MACOS_PRODUCER_TEST,
  PLAYWRIGHT_MACOS_RECIPE,
  PLAYWRIGHT_MACOS_RUN_DEFINITION,
  PLAYWRIGHT_RECIPE,
} from "./owned-playwright-paths";
import { playwrightMacosWorkflowRegistered } from "./owned-playwright-routes";
import { canonicalBunTestLine, unitCommand } from "./owned-unit-commands";

export function unconditionalRecipeCommands(body: string): string[] {
  const rawLines = body.split("\n").map((line) => line.trim());
  if (rawLines.some((line) => line.startsWith("#!"))) return [];
  const lines = rawLines.filter((line) => line.length > 0 && !line.startsWith("#"));
  if (
    lines.length === 0 ||
    lines.some(
      (line) =>
        /[;|&`$<>\\]/.test(line) ||
        /(?:^|\s)(?:if|then|elif|else|fi|for|while|case|esac)\b/.test(line) ||
        !["bun", "python3", "just", "uvx"].includes(
          line === HOST_EVIDENCE_PRECONDITIONS[1] || line === CLASSIC_GENERATION_EVIDENCE_CONSUMER
            ? "bun"
            : (unitCommand(line)[0] ?? ""),
        ),
    )
  )
    return [];
  return lines;
}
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
export function normalizeMovedRuntimeAssetCommands(lines: string[]): string[] | undefined {
  const leadingAssetsIndex = uniqueCommandIndex(lines, RUNTIME_ASSET_TEST_MARKER);
  const ownedMarkerIndex = uniqueCommandIndex(
    lines,
    "./scripts/quality/owned-source-inventory_test.ts",
  );
  if (leadingAssetsIndex !== 0 && ownedMarkerIndex !== lines.length - 1) return lines;
  const indexes = movedRuntimeAssetCommandIndexes(lines);
  if (!indexes) return undefined;
  const [assetIndex, hostIndex, ownedIndex, moonIndex] = indexes;
  if (hostIndex === 0 && ownedIndex === 1 && moonIndex === 2 && assetIndex === 3) return lines;
  if (assetIndex !== 0 || hostIndex !== 1 || moonIndex !== 2 || ownedIndex !== lines.length - 1)
    return undefined;
  return [
    HOST_EVIDENCE_TEST_COMMAND,
    OWNED_VALIDATION_COMMAND,
    MOON_CACHE_OWNER_COMMAND,
    ...lines.slice(assetIndex, assetIndex + 1),
    ...lines.slice(3, -1),
  ];
}
