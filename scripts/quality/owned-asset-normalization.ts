import {
  CLASSIC_GENERATION_EVIDENCE_CONSUMER,
  CLASSIC_GENERATION_EVIDENCE_PRODUCER,
  CLASSIC_GENERATION_EVIDENCE_TEST_COMMAND,
  HOST_EVIDENCE_TEST_COMMAND,
  MATHJAX_UNUSED_AUDIT_TEST,
  OWNED_VALIDATION_COMMAND,
  RUNTIME_ASSET_TEST_MARKER,
} from "./owned-asset-paths";
import { MOON_CACHE_OWNER_COMMAND } from "./owned-input-paths";
import { NATIVE_WIDTH_HASH_TEST } from "./owned-input-sets";
import {
  HTML_FEATURE_CATALOG_TEST,
  PLAYWRIGHT_RECIPE,
  PLAYWRIGHT_TESTS,
} from "./owned-playwright-paths";
import { unitCommand } from "./owned-unit-commands";

export function movedRuntimeAssetCommandIndexes(lines: string[]): number[] | undefined {
  const assetIndex = uniqueCommandIndex(lines, RUNTIME_ASSET_TEST_MARKER);
  const ownedIndexes = lines.flatMap((line, index) =>
    line === OWNED_VALIDATION_COMMAND ? [index] : [],
  );
  const hostIndexes = lines.flatMap((line, index) =>
    line === HOST_EVIDENCE_TEST_COMMAND ? [index] : [],
  );
  const moonIndexes = lines.flatMap((line, index) =>
    line === MOON_CACHE_OWNER_COMMAND ? [index] : [],
  );
  const ownedIndex = ownedIndexes[0];
  const hostIndex = hostIndexes[0];
  const moonIndex = moonIndexes[0];
  if (
    assetIndex === undefined ||
    ownedIndex === undefined ||
    ownedIndexes.length !== 1 ||
    hostIndex === undefined ||
    hostIndexes.length !== 1 ||
    moonIndex === undefined ||
    moonIndexes.length !== 1
  )
    return undefined;
  return [assetIndex, hostIndex, ownedIndex, moonIndex];
}
export function uniqueCommandIndex(lines: string[], marker: string): number | undefined {
  const indexes = lines.flatMap((line, index) => {
    const words = unitCommand(line);
    return words.filter((word) => word === marker).length === 1 ? [index] : [];
  });
  return indexes.length === 1 ? indexes[0] : undefined;
}
export function removeClassicGenerationEvidenceCommands(lines: string[]): string[] | undefined {
  const consumerIndexes = lines.flatMap((line, index) =>
    line.trim() === CLASSIC_GENERATION_EVIDENCE_CONSUMER ? [index] : [],
  );
  const consumerIndex = consumerIndexes[0];
  if (
    consumerIndexes.length !== 1 ||
    consumerIndex === undefined ||
    contextIndependentClassicProducerForbidden(lines)
  )
    return undefined;
  return lines.flatMap((line, index) =>
    index === consumerIndex ? [CLASSIC_GENERATION_EVIDENCE_TEST_COMMAND] : [line],
  );
}
function contextIndependentClassicProducerForbidden(lines: string[]): boolean {
  return lines.some((line) => line.trim() === CLASSIC_GENERATION_EVIDENCE_PRODUCER);
}
export function restoreReviewedBrowserContractProcess(lines: string[]): string[] | undefined {
  if (lines.at(-1) !== `just ${PLAYWRIGHT_RECIPE}`) return undefined;
  const prepared = lines.slice(0, -1);
  if (
    prepared.some(
      (line) =>
        line === `just ${PLAYWRIGHT_RECIPE}` ||
        PLAYWRIGHT_TESTS.some((name) => unitCommand(line).includes(`./${name}`)),
    )
  )
    return undefined;
  const pure = "./scripts/html/interim-feature-results_test.ts";
  const badge = "./scripts/html/compare-toc-evidence_test.ts";
  const pureIndex = prepared.findIndex((line) => unitCommand(line).at(-1) === pure);
  const badgeIndex = prepared.findIndex((line) => unitCommand(line).at(-1) === badge);
  if (pureIndex < 0 || badgeIndex < 0) return undefined;
  prepared[badgeIndex] += ` ./${PLAYWRIGHT_TESTS[1]}`;
  prepared.splice(
    pureIndex + 1,
    0,
    `bun test --path-ignore-patterns 'tmp/**' ./${HTML_FEATURE_CATALOG_TEST}`,
  );
  return prepared;
}
export function normalizeNativeWidthTestCommand(lines: string[]): string[] | undefined {
  // 既知の recipe を固定し、canonical runtime-bundles command 内だけを認識する。
  const nativeWidthIndexes = lines.flatMap((line, index) =>
    unitCommand(line).includes(`./${NATIVE_WIDTH_HASH_TEST}`) ? [index] : [],
  );
  if (nativeWidthIndexes.length > 1) return undefined;

  const normalized = [...lines];
  const nativeWidthIndex = nativeWidthIndexes[0];
  if (nativeWidthIndex !== undefined) {
    const line = normalized[nativeWidthIndex];
    const words = line ? unitCommand(line) : [];
    const runtimeBundleIndexes = normalized.flatMap((candidate, index) => {
      const candidateWords = unitCommand(candidate);
      return candidateWords.includes("./scripts/runtime-bundles/runtime-fragment-loader_test.ts")
        ? [index]
        : [];
    });
    const mathJaxIndex = words.indexOf(`./${MATHJAX_UNUSED_AUDIT_TEST}`);
    const nativeWidthIndexInCommand = words.indexOf(`./${NATIVE_WIDTH_HASH_TEST}`);
    if (
      !line ||
      runtimeBundleIndexes.length !== 1 ||
      nativeWidthIndex !== runtimeBundleIndexes[0] ||
      words[0] !== "bun" ||
      words[1] !== "test" ||
      mathJaxIndex < 0 ||
      mathJaxIndex !== words.length - 2 ||
      nativeWidthIndexInCommand !== mathJaxIndex + 1 ||
      words.at(-1) !== `./${NATIVE_WIDTH_HASH_TEST}` ||
      words.filter((word) => word === `./${NATIVE_WIDTH_HASH_TEST}`).length !== 1 ||
      line.split(`./${NATIVE_WIDTH_HASH_TEST}`).length !== 2
    ) {
      return undefined;
    }
    const withoutFocusedTest = line.replace(` ./${NATIVE_WIDTH_HASH_TEST}`, "");
    if (withoutFocusedTest === line) return undefined;
    normalized[nativeWidthIndex] = withoutFocusedTest;
  }
  return normalized;
}
