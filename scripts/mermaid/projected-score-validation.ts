import type { z } from "zod";
import type { paintProjectedReferenceEvidenceSchema } from "./paint-reference-schema";
import { sameStrings } from "./score-array-comparison";
import type { ProjectedPair, ProjectedScore } from "./score-expectation";
import type { scoreRowSchema } from "./score-row-schema";

export function projectedMatchesEvidence(
  projected: ProjectedScore,
  pair: ProjectedPair,
  projectedScore: number | undefined,
): boolean {
  const metrics = pair.projectedMetrics,
    integrity = pair.structuralIntegrity;
  return (
    projected.score === projectedScore &&
    projected.structuralIntegrityAccepted === integrity.accepted &&
    sameStrings(projected.reasons, integrity.reasons) &&
    projected.maxTransformDelta === integrity.maxTransformDelta &&
    projected.fullCanvasRmseScore === metrics.fullCanvasRmseScore &&
    projected.fullCanvasMaeScore === metrics.fullCanvasMaeScore &&
    projected.contentRmseScore === metrics.contentRmseScore &&
    projected.contentMaeScore === metrics.contentMaeScore &&
    projected.width === metrics.width &&
    projected.height === metrics.height &&
    projected.roi.x === metrics.roi.x &&
    projected.roi.y === metrics.roi.y &&
    projected.roi.width === metrics.roi.width &&
    projected.roi.height === metrics.roi.height &&
    metrics.score === projectedScore
  );
}

export function validateProjectedManifest(
  evidence: z.infer<typeof paintProjectedReferenceEvidenceSchema>,
  expectedSlugs: string[],
) {
  const actual = evidence.pairs.map((pair) => pair.slug);
  if (!sameStrings(actual, expectedSlugs))
    throw new Error("Paint-projected reference manifest inventory differs");
  for (const pair of evidence.pairs) {
    if (
      (pair.structuralIntegrity.accepted &&
        pair.projectedReference.paintVisibilitySha256.length !== 64) ||
      pair.projectedReference.graphicsElementCount < 1 ||
      pair.projectedReference.width !== pair.projectedMetrics.width ||
      pair.projectedReference.height !== pair.projectedMetrics.height ||
      pair.projectedMetrics.score !==
        Math.min(
          pair.projectedMetrics.fullCanvasRmseScore,
          pair.projectedMetrics.fullCanvasMaeScore,
          pair.projectedMetrics.contentRmseScore,
          pair.projectedMetrics.contentMaeScore,
        ) ||
      pair.projectedMetrics.roi.x + pair.projectedMetrics.roi.width >
        pair.projectedReference.width ||
      pair.projectedMetrics.roi.y + pair.projectedMetrics.roi.height >
        pair.projectedReference.height ||
      (pair.structuralIntegrity.accepted &&
        (pair.structuralIntegrity.reasons.length !== 0 ||
          pair.structuralIntegrity.maxTransformDelta > 0.00001)) ||
      (!pair.structuralIntegrity.accepted &&
        pair.structuralIntegrity.reasons.length === 0 &&
        pair.structuralIntegrity.maxTransformDelta <= 0.00001)
    ) {
      throw new Error(`Paint-projected reference manifest row is inconsistent: ${pair.slug}`);
    }
  }
}

export function expectedProjectedScore(
  projected: NonNullable<z.infer<typeof scoreRowSchema>["paintProjectedReference"]>,
): number {
  return Math.min(
    projected.fullCanvasRmseScore,
    projected.fullCanvasMaeScore,
    projected.contentRmseScore,
    projected.contentMaeScore,
  );
}
