import fs from "node:fs";
import path from "node:path";
import type { JsonValue } from "./dynamic-state";
import {
  assertCatalogComplete,
  assertFeatureResultsComplete,
  type FeatureCaseResult,
  type FeatureCatalog,
  type FeatureResultStatus,
} from "./feature-catalog";

export function readInterimFeatureResults(resultsPath: string): FeatureCaseResult[] {
  return readReleaseFeatureResults(resultsPath, "interim", 90);
}

export function readRelease95FeatureResults(resultsPath: string): FeatureCaseResult[] {
  return readReleaseFeatureResults(resultsPath, "release95", 95);
}

function readReleaseFeatureResults(
  resultsPath: string,
  phase: "interim" | "release95",
  threshold: 90 | 95,
): FeatureCaseResult[] {
  const value = JSON.parse(fs.readFileSync(path.resolve(resultsPath), "utf8")) as JsonValue;
  if (
    typeof value !== "object" ||
    value === null ||
    Array.isArray(value) ||
    value.phase !== phase ||
    value.threshold !== threshold ||
    !Array.isArray(value.results)
  )
    throw new Error(`${phase} feature evidence requires its explicit phase/${threshold} envelope`);
  return value.results.map((entry) => {
    if (
      typeof entry !== "object" ||
      entry === null ||
      Array.isArray(entry) ||
      typeof entry.caseId !== "string" ||
      entry.caseId.length === 0 ||
      !isStatus(entry.status) ||
      typeof entry.features !== "object" ||
      entry.features === null ||
      Array.isArray(entry.features)
    )
      throw new Error(`invalid ${phase} feature result`);
    const features: Record<string, FeatureResultStatus> = {};
    for (const [feature, status] of Object.entries(entry.features)) {
      if (!isStatus(status)) throw new Error(`invalid ${phase} feature status`);
      features[feature] = status;
    }
    return { caseId: entry.caseId, status: entry.status, features };
  });
}

function isStatus(value: JsonValue | undefined): value is FeatureResultStatus {
  return value === "passed" || value === "failed" || value === "unverified";
}

export function assertInterimFeatureResultReportsComplete(
  catalog: FeatureCatalog,
  visualPath: string,
  scriptPath: string,
): void {
  assertCatalogComplete(catalog);
  assertFeatureResultsComplete(catalog, [
    ...readInterimFeatureResults(visualPath),
    ...readInterimFeatureResults(scriptPath),
  ]);
}

export function assertRelease95FeatureResultReportsComplete(
  catalog: FeatureCatalog,
  visualPath: string,
  scriptPath: string,
): void {
  assertCatalogComplete(catalog);
  assertFeatureResultsComplete(catalog, [
    ...readRelease95FeatureResults(visualPath),
    ...readRelease95FeatureResults(scriptPath),
  ]);
}
