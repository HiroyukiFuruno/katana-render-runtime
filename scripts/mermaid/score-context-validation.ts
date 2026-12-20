import type { z } from "zod";
import type { contextSchema } from "./full-score-contract";

export function validateExpectedSlugSet(
  language: "en" | "ja",
  expectedSlugs: string[],
  expectedCount: number,
): void {
  if (expectedSlugs.length !== expectedCount || new Set(expectedSlugs).size !== expectedCount) {
    throw new Error(`${language} expected fixture inventory is not the fixed complete inventory`);
  }
}

export function validateScoreContext(
  language: "en" | "ja",
  context: z.infer<typeof contextSchema>,
  geometrySlugs: string[],
  expectedRole: "reference" | "native-product",
  expectedNativePngSha256: ReadonlyMap<string, string> | undefined,
): void {
  if (
    (expectedRole === "native-product" && context.comparisonRole !== "native-product") ||
    (expectedRole === "reference" && context.comparisonRole === "native-product")
  ) {
    throw new Error(`${language} comparison role does not match its trusted caller`);
  }
  if (
    expectedRole === "native-product" &&
    geometrySlugs.some((slug) => expectedNativePngSha256?.has(slug) !== true)
  ) {
    throw new Error(`${language} native PNG pins are incomplete for geometry acceptance`);
  }
  const expectedSemantics =
    geometrySlugs.length === 0
      ? "rgb-v1"
      : expectedRole === "native-product"
        ? "actual-png-paint-aligned-rgb-channel-edge-support-v2+paint-projected-reference-v1"
        : "rgb-v1+paint-projected-reference-v1";
  if (
    context.scoreSemantics !== expectedSemantics ||
    (geometrySlugs.length === 0) === (context.paintProjectedReferenceEvidence !== undefined)
  ) {
    throw new Error(`${language} comparison score semantics are incomplete`);
  }
}
