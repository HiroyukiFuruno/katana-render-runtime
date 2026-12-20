import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import {
  inspectOwnedValidationContract,
  inspectParserBodyOnloadRoute,
} from "./owned-validation-contract";
import { updateFixtureTypecheck, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { parserFixture } from "./validation-template-copy";

export function validationMermaidRoutes(): void {
  test.each(
    (
      [
        [
          "evidence",
          "./scripts/mermaid/native_frame_evidence_test.ts",
          "./scripts/mermaid/native_frame_build_proof_test.ts",
          "./scripts/mermaid/native_frame_capture_context_test.ts",
        ],
        [
          "build proof",
          "./scripts/mermaid/native_frame_build_proof_test.ts",
          "./scripts/mermaid/native_render_provenance_test.ts",
          "./scripts/mermaid/native_frame_evidence_test.ts",
        ],
        [
          "product score",
          "./scripts/mermaid/native_product_score_test.ts",
          "./scripts/quality/duplication-check_test.ts",
          "./scripts/runtime-bundles/runtime-bundle-checks_test.ts",
        ],
        [
          "capture context",
          "./scripts/mermaid/native_frame_capture_context_test.ts",
          "./scripts/mermaid/native_frame_evidence_test.ts",
          "./scripts/mermaid/native-render-batch_test.ts",
        ],
      ] as const
    ).flatMap(([label, token, previous, next]) =>
      (["missing", "duplicated", "moved"] as const).map(
        (mutation) => [label, mutation, token, previous, next] as const,
      ),
    ),
  )("native %s registration rejects %s drift", (_testName, mutation, token, previous, next) => {
    const root = parserFixture();
    const recipe = actualRecipeBody("runtime-asset-script-test");
    expect(recipe).toContain(token);
    const mutated =
      mutation === "missing"
        ? recipe.replace(` ${token}`, "")
        : mutation === "duplicated"
          ? recipe.replace(` ${token}`, ` ${token} ${token}`)
          : recipe
              .replace(` ${token}`, "")
              .replace(` ${previous} ${next}`, ` ${token} ${previous} ${next}`);
    expect(mutated).not.toBe(recipe);
    recipes(root, { "runtime-asset-script-test": mutated });
    track(root);
    expect(inspectOwnedValidationContract(root).issues).toContainEqual(
      expect.objectContaining({
        code: "parser-body-onload-test-unregistered",
        path: "runtime-asset-script-test",
      }),
    );
  });

  test.each([
    ["missing", (recipe: string, token: string) => recipe.replace(` ${token}`, "")],
    [
      "moved",
      (recipe: string, token: string) =>
        recipe
          .replace(` ${token}`, "")
          .replace(
            " ./scripts/runtime-bundles/runtime-unused-check_test.ts",
            ` ${token} ./scripts/runtime-bundles/runtime-unused-check_test.ts`,
          ),
    ],
    ["duplicated", (recipe: string, token: string) => recipe.replace(token, `${token} ${token}`)],
  ])(
    "the runtime bundle fingerprint test is required in its reviewed recipe position (%s)",
    (_label, mutate) => {
      const root = parserFixture();
      const fingerprintTest = "./scripts/runtime-bundles/runtime-bundle-tool-fingerprint_test.ts";
      const recipe = actualRecipeBody("runtime-unused-script-regression-run");
      expect(recipe).toContain(fingerprintTest);
      expect(
        inspectParserBodyOnloadRoute(root).issues.filter((issue) =>
          issue.code.startsWith("parser-body-onload-"),
        ),
      ).toEqual([]);

      recipes(root, { "runtime-unused-script-regression-run": mutate(recipe, fingerprintTest) });
      track(root);
      expect(inspectOwnedValidationContract(root).issues).toContainEqual(
        expect.objectContaining({
          code: "parser-body-onload-test-unregistered",
          path: "runtime-asset-script-test",
        }),
      );
    },
  );

  test("the scoped parser route skips unrelated TypeScript profiles", () => {
    const root = parserFixture();
    const unrelatedProfile = "scripts/quality/tsconfig-owned-native-width-trace.json";
    updateFixtureTypecheck(root, (script) => `${script} && tsc -p ${unrelatedProfile} --noEmit`);
    writeJson(root, unrelatedProfile, {
      compilerOptions: { strict: false },
      files: ["../tool.ts"],
    });
    track(root);

    const report = inspectParserBodyOnloadRoute(root);
    expect(report.binding.canonicalTypeScope).toBe(true);
    expect(report.binding.producerTypeScope).toBe(true);
    expect(report.issues).not.toContainEqual(
      expect.objectContaining({ code: "type-project-not-strict", path: unrelatedProfile }),
    );
    const fullReport = inspectOwnedValidationContract(root);
    expect(fullReport.issues).toContainEqual(
      expect.objectContaining({ code: "type-project-not-strict", path: unrelatedProfile }),
    );
  });

  test("the scoped parser route rejects a non-strict required profile", () => {
    const root = parserFixture();
    const profile = "scripts/quality/tsconfig-owned-native-html-parser.json";
    const configPath = path.join(root, profile);
    const config = JSON.parse(fs.readFileSync(configPath, "utf8")) as {
      compilerOptions: { strict: boolean };
      files: string[];
    };
    config.compilerOptions.strict = false;
    writeJson(root, profile, config);
    track(root);

    const report = inspectParserBodyOnloadRoute(root);
    expect(report.issues).toContainEqual(
      expect.objectContaining({ code: "type-project-not-strict", path: profile }),
    );
  });
}
