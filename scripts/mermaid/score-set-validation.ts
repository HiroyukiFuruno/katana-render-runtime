import type { z } from "zod";
import type {
  contextSchema,
  inventorySchema,
  LanguageScoreAcceptance,
} from "./full-score-contract";
import type { paintProjectedReferenceEvidenceSchema } from "./paint-reference-schema";
import { sameStrings } from "./score-array-comparison";
import type { ScoreRow } from "./score-expectation";
import { scoreRowIsInvalid } from "./score-row-validation";

export function isAcceptedScoreSet(
  scores: ScoreRow[],
  inventory: z.infer<typeof inventorySchema>,
  expectedSlugs: string[],
  expectedCount: number,
  projectedEvidence: z.infer<typeof paintProjectedReferenceEvidenceSchema> | null,
  context: z.infer<typeof contextSchema>,
  expectedRole: "reference" | "native-product",
  expectedNativePngSha256: ReadonlyMap<string, string> | undefined,
  knownFailures: LanguageScoreAcceptance["failures"],
): boolean {
  if (
    !sameStrings(inventory.expected, expectedSlugs) ||
    !sameStrings(inventory.scored, expectedSlugs) ||
    inventory.skippedEmpty.length !== 0 ||
    context.expectedSlugCount !== expectedCount ||
    scores.length + knownFailures.length !== expectedCount ||
    new Set([...scores.map((row) => row.slug), ...knownFailures.map((failure) => failure.slug)])
      .size !== expectedCount ||
    !sameStrings(
      [...scores.map((row) => row.slug), ...knownFailures.map((failure) => failure.slug)].sort(),
      [...expectedSlugs].sort(),
    )
  ) {
    return false;
  }
  return !scores.some((row) =>
    scoreRowIsInvalid(row, projectedEvidence, context, expectedRole, expectedNativePngSha256),
  );
}
