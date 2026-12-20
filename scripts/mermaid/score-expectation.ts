import type { z } from "zod";
import type { paintProjectedReferenceEvidenceSchema } from "./paint-reference-schema";
import type { scoreRowSchema } from "./score-row-schema";

export type ScoreRow = z.infer<typeof scoreRowSchema>;
export type ProjectedPair = z.infer<typeof paintProjectedReferenceEvidenceSchema>["pairs"][number];
export type ProjectedScore = NonNullable<ScoreRow["paintProjectedReference"]>;
export type ScoreEvidenceExpectation =
  { role: "reference" } | { role: "native-product"; pngSha256BySlug: ReadonlyMap<string, string> };
