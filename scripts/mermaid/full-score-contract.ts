import { z } from "zod";
import type { scoreRowSchema } from "./score-row-schema";

export const inventorySchema = z
  .object({
    contract: z.literal("explicit-fixture-directory-and-glob"),
    expected: z.array(z.string()),
    scored: z.array(z.string()),
    skippedEmpty: z.array(z.object({ slug: z.string(), reason: z.string() }).strict()),
  })
  .strict();

export const contextSchema = z
  .object({
    mode: z.literal("strictVendorOriginal"),
    scope: z.literal("formal"),
    expectedSlugCount: z.number().int().positive(),
    emptySlugCount: z.literal(0),
    scoreThreshold: z.literal(99),
    formalAccepted: z.literal(false),
    independentGold: z.literal(false),
    comparisonRole: z.enum(["reference", "native-product"]).optional(),
    scoreSemantics: z.enum([
      "rgb-v1",
      "rgb-v1+paint-projected-reference-v1",
      "actual-png-paint-aligned-rgb-channel-edge-support-v2+paint-projected-reference-v1",
    ]),
    paintProjectedReferenceEvidence: z
      .object({
        path: z.literal("paint-projected-reference-evidence.json"),
        sha256: z.string().regex(/^[a-f0-9]{64}$/),
      })
      .strict()
      .optional(),
  })
  .strict();

export const nativeProductFailureSchema = z
  .object({
    slug: z.string().min(1),
    reason: z.literal("paint-projected-raster-dimensions-differ"),
    official: z
      .object({ width: z.number().int().positive(), height: z.number().int().positive() })
      .strict(),
    actual: z
      .object({ width: z.number().int().positive(), height: z.number().int().positive() })
      .strict(),
  })
  .strict()
  .refine(
    (failure) =>
      failure.official.width !== failure.actual.width ||
      failure.official.height !== failure.actual.height,
    {
      message: "known dimension failure must contain a dimension mismatch",
    },
  );

export interface LanguageScoreAcceptance {
  fixtureCount: number;
  minimumScore: number;
  accepted: boolean;
  scores: Array<z.infer<typeof scoreRowSchema>>;
  failures: Array<{
    slug: string;
    reason: string;
    official: { width: number; height: number };
    actual: { width: number; height: number };
  }>;
}

export interface FullScoreAcceptance {
  language: "en" | "ja";
  fixtureCount: number;
  minimumScore: number;
  accepted: boolean;
}

export interface FullScoreFailure {
  kind: "failure";
  language: "en" | "ja";
  error: string;
  accepted: false;
}

export type FullScoreResult = FullScoreAcceptance | FullScoreFailure;
