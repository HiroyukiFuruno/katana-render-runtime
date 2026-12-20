import type { z } from "zod";
import type { contextSchema } from "./full-score-contract";
import type { paintProjectedReferenceEvidenceSchema } from "./paint-reference-schema";
import { expectedProjectedScore, projectedMatchesEvidence } from "./projected-score-validation";
import { ReferenceScorePolicy } from "./reference_score_policy";
import { isNeutralGeometryTargetSlug } from "./reference_svg_geometry";
import type { ProjectedPair, ProjectedScore, ScoreRow } from "./score-expectation";

export function scoreRowIsInvalid(
  row: ScoreRow,
  projectedEvidence: z.infer<typeof paintProjectedReferenceEvidenceSchema> | null,
  context: z.infer<typeof contextSchema>,
  expectedRole: "reference" | "native-product",
  expectedNativePngSha256: ReadonlyMap<string, string> | undefined,
): boolean {
  const threshold = new ReferenceScorePolicy(99).thresholdFor(row.slug),
    geometry = isNeutralGeometryTargetSlug(row.slug),
    projected = row.paintProjectedReference,
    shape = row.actualPngShape,
    projectedScore = projected === undefined ? undefined : expectedProjectedScore(projected),
    shapeScore =
      shape === undefined ? undefined : Math.min(shape.fullCanvasScore, shape.foregroundUnionScore),
    rgbScore = Math.min(
      row.canvasRmseScore,
      row.canvasMaeScore,
      row.contentRmseScore,
      row.contentMaeScore,
    ),
    pair = projectedEvidence?.pairs.find((item) => item.slug === row.slug),
    semanticsValid = geometry
      ? expectedRole === "native-product"
        ? isNativeGeometryScoreValid(
            row,
            projected,
            shape,
            pair,
            projectedScore,
            shapeScore,
            context,
            expectedNativePngSha256,
          )
        : isReferenceGeometryScoreValid(row, projected, shape, pair, projectedScore, context)
      : row.scoreSemantics === "rgb-v1" && projected === undefined && shape === undefined;
  return (
    row.minScore !== threshold.minScore ||
    row.exceptionReason !== threshold.reason ||
    row.rgbScore !== rgbScore ||
    !semanticsValid ||
    row.score !==
      (geometry
        ? expectedRole === "native-product"
          ? Math.min(projectedScore ?? 0, shapeScore ?? 0)
          : projectedScore
        : rgbScore) ||
    row.passed !==
      (row.score >= row.minScore &&
        (projected?.structuralIntegrityAccepted ?? true) &&
        (shape === undefined || shape.score >= row.minScore))
  );
}

function isNativeGeometryScoreValid(
  row: ScoreRow,
  projected: ProjectedScore | undefined,
  shape: NonNullable<ScoreRow["actualPngShape"]> | undefined,
  pair: ProjectedPair | undefined,
  projectedScore: number | undefined,
  shapeScore: number | undefined,
  context: z.infer<typeof contextSchema>,
  expectedNativePngSha256: ReadonlyMap<string, string> | undefined,
): boolean {
  return (
    row.scoreSemantics ===
      "actual-png-paint-aligned-rgb-channel-edge-support-v2+paint-projected-reference-v1" &&
    projected !== undefined &&
    shape !== undefined &&
    pair !== undefined &&
    context.paintProjectedReferenceEvidence?.sha256 === projected.evidenceSha256 &&
    projected.score === projectedScore &&
    shape.policy === "paint-aligned-rgb-channel-edge-support-v2" &&
    shape.score === shapeScore &&
    shape.officialPngSha256 === pair.official.sourcePngSha256 &&
    expectedNativePngSha256?.get(row.slug) === shape.actualPngSha256 &&
    shape.projectedReferencePngSha256 === pair.projectedReference.pngSha256 &&
    shape.projectionEvidenceSha256 === projected?.evidenceSha256 &&
    shape.width === pair.projectedMetrics.width &&
    shape.height === pair.projectedMetrics.height &&
    isRasterBoundsInsideCanvas(shape) &&
    projectedMatchesEvidence(projected, pair, projectedScore)
  );
}

function isRasterBoundsInsideCanvas(raster: NonNullable<ScoreRow["actualPngShape"]>): boolean {
  return (
    raster.roi.x + raster.roi.width <= raster.width &&
    raster.roi.y + raster.roi.height <= raster.height
  );
}

function isReferenceGeometryScoreValid(
  row: ScoreRow,
  projected: ProjectedScore | undefined,
  shape: NonNullable<ScoreRow["actualPngShape"]> | undefined,
  pair: ProjectedPair | undefined,
  projectedScore: number | undefined,
  context: z.infer<typeof contextSchema>,
): boolean {
  return (
    row.scoreSemantics === "paint-projected-reference-v1" &&
    projected !== undefined &&
    shape === undefined &&
    pair !== undefined &&
    context.paintProjectedReferenceEvidence?.sha256 === projected.evidenceSha256 &&
    projectedMatchesEvidence(projected, pair, projectedScore)
  );
}
