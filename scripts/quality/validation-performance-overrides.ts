import { expect, test } from "bun:test";
import { inspectStandalonePerformanceRoute } from "./owned-validation-contract";
import { buildMutations } from "./validation-build-mutations";
import { coverageMutations } from "./validation-coverage-mutations";
import {
  performanceHarnessFixture,
  performanceHarnessRecipes,
} from "./validation-performance-recipe";
import { actualRecipeBody } from "./validation-recipe-headers";

export function validationPerformanceOverrides(): void {
  test.each([...buildMutations, ...coverageMutations])(
    "standalone performance recipe %s rejects %s → %s (%s)",
    (recipe, before, after) => {
      const root = performanceHarnessFixture();
      const original = actualRecipeBody(recipe);
      expect(original).toContain(before);
      const mutated = original.replace(before, after);
      expect(mutated).not.toBe(original);
      performanceHarnessRecipes(root, { [recipe]: mutated });
      expect(inspectStandalonePerformanceRoute(root).issues).toContainEqual(
        expect.objectContaining({ code: "performance-harness-recipe-unverified", path: recipe }),
      );
    },
  );
}
