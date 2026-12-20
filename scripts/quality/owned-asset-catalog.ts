import { HTML_FEATURE_CATALOG_TEST } from "./owned-playwright-paths";
import { unitCommand } from "./owned-unit-commands";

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
