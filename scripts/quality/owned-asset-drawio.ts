import { normalizeNativeWidthTestCommand } from "./owned-asset-normalization";
import {
  FROZEN_NATIVE_UNIT_PATH,
  MATHJAX_UNUSED_AUDIT_COMMAND,
  MATHJAX_UNUSED_STANDARD_GATE_COMMAND,
} from "./owned-asset-paths";
import { removeReviewedRuntimeAssetTests } from "./owned-asset-tests";
import { HTML_FEATURE_CATALOG_TEST, PARSER_TEST_RECIPE_SHA256 } from "./owned-playwright-paths";
import { sha } from "./owned-source-safety";
import { unitCommand } from "./owned-unit-commands";

export function reviewedRuntimeAssetTestCommandsWithoutClassic(
  lines: string[],
): string[] | undefined {
  const withoutDrawioTests = removeReviewedDrawioTestCommands(lines);
  if (!withoutDrawioTests) return undefined;
  const normalized = normalizeNativeWidthTestCommand(withoutDrawioTests);
  if (!normalized) return undefined;
  const withoutAudit = removeTerminalRecipeCommand(normalized, MATHJAX_UNUSED_AUDIT_COMMAND);
  if (!withoutAudit) return undefined;
  const withoutStandardGate = withoutAudit.includes(MATHJAX_UNUSED_STANDARD_GATE_COMMAND)
    ? removeTerminalRecipeCommand(withoutAudit, MATHJAX_UNUSED_STANDARD_GATE_COMMAND)
    : withoutAudit;
  if (
    !withoutStandardGate ||
    withoutStandardGate.some((line) => unitCommand(line).includes(FROZEN_NATIVE_UNIT_PATH))
  )
    return undefined;

  const withoutReviewedTests = removeReviewedRuntimeAssetTests(withoutStandardGate);
  const digest = withoutReviewedTests ? sha(withoutReviewedTests.join("\n")) : "none";
  return withoutReviewedTests && digest === PARSER_TEST_RECIPE_SHA256
    ? withoutReviewedTests
    : undefined;
}
function removeReviewedDrawioTestCommands(lines: string[]): string[] | undefined {
  const anchor =
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/reference_score_test.ts ./scripts/drawio/official-runtime-determinism_test.ts ./scripts/drawio/official-source-fonts_test.ts";
  const commands = [
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/official-renderer_source_test.ts ./scripts/drawio/official-resource-resolver_test.ts ./scripts/drawio/resource_image_validation_test.ts",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/svg_capture_test.ts ./scripts/drawio/full_compare_inventory_test.ts",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/svg_capture_browser_test.ts",
    "bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/reference-pairs_test.ts",
  ];
  const matches = lines.flatMap((line, index) =>
    /\.\/scripts\/drawio\/(?:official-renderer_source|official-resource-resolver|resource_image_validation|svg_capture(?:_browser)?|full_compare_inventory|reference-pairs)_test\.ts/.test(
      line,
    )
      ? [index]
      : [],
  );
  if (matches.length === 0) return lines;
  const anchorIndex = lines.indexOf(anchor);
  if (
    matches.length !== commands.length ||
    anchorIndex < 0 ||
    lines.lastIndexOf(anchor) !== anchorIndex ||
    !commands.every((command, offset) => lines[anchorIndex + offset + 1] === command)
  )
    return undefined;
  return lines.filter((_, index) => !matches.includes(index));
}
function removeTerminalRecipeCommand(lines: string[], command: string): string[] | undefined {
  const indexes = lines.flatMap((line, index) => (line === command ? [index] : []));
  if (indexes.length > 1) return undefined;
  if (indexes.length === 0) return lines;
  return indexes[0] === lines.length - 1 ? lines.slice(0, -1) : undefined;
}
export function restoreReviewedFeatureCatalogTestProcess(lines: string[]): string[] | undefined {
  const featureTest = `./${HTML_FEATURE_CATALOG_TEST}`;
  const pureHtmlTests = [
    "./scripts/html/visual-state-fidelity_test.ts",
    "./scripts/html/dynamic-fidelity_test.ts",
    "./scripts/html/interim-feature-results_test.ts",
  ];
  const featureIndexes = lines.flatMap((line, index) =>
    unitCommand(line).includes(featureTest) ? [index] : [],
  );
  const pureIndexes = lines.flatMap((line, index) =>
    pureHtmlTests.some((testPath) => unitCommand(line).includes(testPath)) ? [index] : [],
  );
  const featureIndex = featureIndexes[0];
  const pureIndex = pureIndexes[0];
  if (
    featureIndexes.length !== 1 ||
    pureIndexes.length !== 1 ||
    featureIndex === undefined ||
    pureIndex === undefined ||
    featureIndex !== pureIndex + 1
  )
    return undefined;

  const featureLine = lines[featureIndex];
  const pureLine = lines[pureIndex];
  const common = ["bun", "test", "--path-ignore-patterns", "tmp/**"];
  if (
    !featureLine ||
    !pureLine ||
    JSON.stringify(unitCommand(featureLine)) !== JSON.stringify([...common, featureTest]) ||
    JSON.stringify(unitCommand(pureLine)) !== JSON.stringify([...common, ...pureHtmlTests])
  )
    return undefined;

  const firstPureTest = pureHtmlTests[0];
  if (!firstPureTest) return undefined;
  const restoredPureLine = pureLine.replace(firstPureTest, `${featureTest} ${firstPureTest}`);
  if (restoredPureLine === pureLine) return undefined;

  const restored = [...lines];
  restored[pureIndex] = restoredPureLine;
  restored.splice(featureIndex, 1);
  return restored;
}
