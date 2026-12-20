import { z } from "zod";
import { projectedRasterBoundsFields } from "./projection-raster-schema";

export const scoreRowSchema = z
  .object({
    slug: z.string().min(1),
    score: z.number().finite().min(0).max(100),
    rgbScore: z.number().finite().min(0).max(100),
    scoreSemantics: z.enum([
      "rgb-v1",
      "paint-projected-reference-v1",
      "actual-png-paint-aligned-rgb-channel-edge-support-v2+paint-projected-reference-v1",
    ]),
    canvasRmseScore: z.number().finite().min(0).max(100),
    canvasMaeScore: z.number().finite().min(0).max(100),
    contentRmseScore: z.number().finite().min(0).max(100),
    contentMaeScore: z.number().finite().min(0).max(100),
    minScore: z.number().finite().min(99).max(100),
    exceptionReason: z.string(),
    passed: z.boolean(),
    paintProjectedReference: z
      .object({
        policy: z.literal("raw-svg-geometry-candidate-computed-paint-v1"),
        score: z.number().finite().min(0).max(100),
        structuralIntegrityAccepted: z.boolean(),
        reasons: z.array(z.string()),
        maxTransformDelta: z.number().finite().min(0),
        fullCanvasRmseScore: z.number().finite().min(0).max(100),
        fullCanvasMaeScore: z.number().finite().min(0).max(100),
        contentRmseScore: z.number().finite().min(0).max(100),
        contentMaeScore: z.number().finite().min(0).max(100),
        evidenceSha256: z.string().regex(/^[a-f0-9]{64}$/),
        ...projectedRasterBoundsFields,
      })
      .strict()
      .optional(),
    actualPngShape: z
      .object({
        policy: z.literal("paint-aligned-rgb-channel-edge-support-v2"),
        score: z.number().finite().min(0).max(100),
        fullCanvasScore: z.number().finite().min(0).max(100),
        foregroundUnionScore: z.number().finite().min(0).max(100),
        officialPngSha256: z.string().regex(/^[a-f0-9]{64}$/),
        actualPngSha256: z.string().regex(/^[a-f0-9]{64}$/),
        projectedReferencePngSha256: z.string().regex(/^[a-f0-9]{64}$/),
        projectionEvidenceSha256: z.string().regex(/^[a-f0-9]{64}$/),
        ...projectedRasterBoundsFields,
      })
      .strict()
      .optional(),
  })
  .strict();
