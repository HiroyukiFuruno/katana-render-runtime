import { z } from "zod";
import {
  contextSchema,
  type FullScoreResult,
  inventorySchema,
  type LanguageScoreAcceptance,
  nativeProductFailureSchema,
} from "./full-score-contract";
import { parsePaintProjectedReferenceEvidence } from "./paint-reference-schema";
import { validateProjectedManifest } from "./projected-score-validation";
import { isNeutralGeometryTargetSlug } from "./reference_svg_geometry";
import { validateExpectedSlugSet, validateScoreContext } from "./score-context-validation";
import type { ScoreEvidenceExpectation } from "./score-expectation";
import { scoreRowSchema } from "./score-row-schema";
import { isAcceptedScoreSet } from "./score-set-validation";

export function requireFullScoreAcceptance(languages: FullScoreResult[]): void {
  const expected = [
    { language: "en", fixtureCount: 59 },
    { language: "ja", fixtureCount: 58 },
  ];
  if (
    languages.length !== expected.length ||
    expected.some((row, index) => {
      const actual = languages[index];
      if (!actual || "kind" in actual) {
        return true;
      }
      return (
        actual.language !== row.language ||
        actual.fixtureCount !== row.fixtureCount ||
        !Number.isFinite(actual.minimumScore) ||
        actual.minimumScore < 99 ||
        actual.accepted !== true
      );
    })
  ) {
    throw new Error("Full Mermaid comparison requires EN59 and JA58 with every score at least 99");
  }
}

export function validateLanguageScoreEvidence(
  language: "en" | "ja",
  expectedSlugs: string[],
  scoresValue: unknown,
  inventoryValue: unknown,
  contextValue: unknown,
  paintProjectedReferenceEvidenceValue?: unknown,
  expectation: ScoreEvidenceExpectation = { role: "reference" },
  knownFailures: LanguageScoreAcceptance["failures"] = [],
): LanguageScoreAcceptance {
  const expectedRole = expectation.role,
    expectedNativePngSha256 =
      expectation.role === "native-product" ? expectation.pngSha256BySlug : undefined;
  const expectedCount = language === "en" ? 59 : 58;
  if (knownFailures.length > 0 && expectedRole !== "native-product") {
    throw new Error(`${language} reference score cannot contain native product failures`);
  }
  const failures = z.array(nativeProductFailureSchema).parse(knownFailures);
  validateExpectedSlugSet(language, expectedSlugs, expectedCount);
  const scores = z.array(scoreRowSchema).parse(scoresValue);
  const inventory = inventorySchema.parse(inventoryValue);
  const context = contextSchema.parse(contextValue);
  const geometrySlugs = expectedSlugs.filter(isNeutralGeometryTargetSlug);
  validateScoreContext(language, context, geometrySlugs, expectedRole, expectedNativePngSha256);
  const projectedEvidence =
    geometrySlugs.length > 0
      ? parsePaintProjectedReferenceEvidence(paintProjectedReferenceEvidenceValue)
      : null;
  if (projectedEvidence !== null) {
    if (projectedEvidence.browser.captureViewportPolicy === undefined) {
      throw new Error("Formal comparison requires current raw viewport projection evidence");
    }
    validateProjectedManifest(projectedEvidence, geometrySlugs);
  }
  if (
    !isAcceptedScoreSet(
      scores,
      inventory,
      expectedSlugs,
      expectedCount,
      projectedEvidence,
      context,
      expectedRole,
      expectedNativePngSha256,
      failures,
    )
  ) {
    throw new Error(`${language} comparison did not score the exact strict inventory`);
  }
  return {
    fixtureCount: scores.length + failures.length,
    minimumScore: failures.length === 0 ? Math.min(...scores.map((row) => row.score)) : 0,
    accepted: failures.length === 0 && scores.every((row) => row.score >= 99 && row.passed),
    scores,
    failures,
  };
}

export type {
  FullScoreAcceptance,
  FullScoreFailure,
  FullScoreResult,
  LanguageScoreAcceptance,
} from "./full-score-contract";
export {
  type PaintProjectedReferenceEvidence,
  paintProjectedReferenceEvidenceSchema,
  parsePaintProjectedReferenceEvidence,
} from "./paint-reference-schema";
