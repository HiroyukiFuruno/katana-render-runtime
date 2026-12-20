import { expect, test } from "bun:test";
import {
  inspectMathJaxUnusedAuditRoute,
  inspectOwnedValidationContract,
  inspectParserBodyOnloadRoute,
} from "./owned-validation-contract";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { strictUnusedRegistrationFixture } from "./validation-strict-fixture";
import { parserFixture } from "./validation-template-copy";

export const frozenNativeUnitCommand =
  "bun test --path-ignore-patterns 'tmp/**' ./scripts/mermaid/native_cli_managed_frozen_build_test.ts";

export const patchedMermaidUnit = "./scripts/runtime-assets/patched-mermaid-build_test.ts";

export const patchedMermaidNeighbors = `./scripts/runtime-assets/mermaid-patched-build-recipe_test.ts ${patchedMermaidUnit} ./scripts/mermaid/official_renderer_i18n_test.ts`;

export function validationNativeCommands(): void {
  test("frozen native unit registration accepts the preflight tail", () => {
    const root = strictUnusedRegistrationFixture();
    const recipe = actualRecipeBody("runtime-asset-script-preflight-run");
    expect(recipe.split("\n").at(-1)).toBe(frozenNativeUnitCommand);
    expect(inspectMathJaxUnusedAuditRoute(root).binding.standardCommandVerified).toBe(true);
  });

  test("patched Mermaid unit registration accepts its current position", () => {
    const root = parserFixture();
    expect(actualRecipeBody("runtime-asset-script-test")).toContain(patchedMermaidNeighbors);
    expect(inspectParserBodyOnloadRoute(root).issues).not.toContainEqual(
      expect.objectContaining({ code: "parser-body-onload-test-unregistered" }),
    );
  });

  test.each([
    ["missing", patchedMermaidNeighbors.replace(` ${patchedMermaidUnit}`, "")],
    [
      "duplicate",
      patchedMermaidNeighbors.replace(
        patchedMermaidUnit,
        `${patchedMermaidUnit} ${patchedMermaidUnit}`,
      ),
    ],
    [
      "misplaced",
      `${patchedMermaidNeighbors.replace(` ${patchedMermaidUnit}`, "")} ${patchedMermaidUnit}`,
    ],
  ] as const)("patched Mermaid unit registration rejects %s", (_name, replacement) => {
    const root = parserFixture();
    const recipe = actualRecipeBody("runtime-asset-script-test");
    expect(recipe).toContain(patchedMermaidNeighbors);
    recipes(root, {
      "runtime-asset-script-test": recipe.replace(patchedMermaidNeighbors, replacement),
    });
    track(root);
    expect(inspectParserBodyOnloadRoute(root).issues).toContainEqual(
      expect.objectContaining({ code: "parser-body-onload-test-unregistered" }),
    );
  });

  test.each([
    "./scripts/runtime-bundles/bundle-utility-types_test.ts",
    "./scripts/runtime-bundles/bundle-utility-vm_test.ts",
    "./scripts/runtime-bundles/bundle-mathjax-contract_test.ts",
    "./scripts/runtime-bundles/bundle-mathjax-errors_test.ts",
    "./scripts/runtime-assets/update-drawio_test.ts",
    "./scripts/runtime-assets/published-asset_test.ts",
    "./scripts/mermaid/native-source-manifest_test.ts",
    "./scripts/mermaid/reference_svg_geometry_test.ts",
  ])("the required runtime asset regression cannot be omitted: %s", (sourceManifestTest) => {
    const root = parserFixture();
    const recipe = actualRecipeBody("runtime-asset-script-test");
    const accepted = inspectParserBodyOnloadRoute(root);
    expect(recipe).toContain(sourceManifestTest);
    expect(
      accepted.issues
        .filter((issue) => issue.code.startsWith("parser-body-onload-"))
        .map((issue) => issue.code),
    ).toEqual([]);

    recipes(root, {
      "runtime-asset-script-test": recipe.replace(` ${sourceManifestTest}`, ""),
    });
    track(root);
    const rejected = inspectOwnedValidationContract(root);
    expect(rejected.issues).toContainEqual(
      expect.objectContaining({
        code: "parser-body-onload-test-unregistered",
        path: "runtime-asset-script-test",
      }),
    );
  });
}
