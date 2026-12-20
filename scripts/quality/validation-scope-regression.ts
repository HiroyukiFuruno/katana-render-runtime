import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectPlaywrightRoute } from "./owned-validation-contract";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { playwrightGeometryTestPath } from "./validation-fixture-playwright";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture } from "./validation-template-copy";

export function validationScopeRegression(): void {
  test("macOS producer registration requires the static checks to run first", () => {
    const root = fixture();
    const action = ".github/actions/native-checks/action.yml";
    const text = fs.readFileSync(path.join(root, action), "utf8");
    const step = text.match(
      /^ {6}- name: Run macOS official producer browser test\n(?: {8}.+\n)+/m,
    )?.[0];
    expect(step).toBeDefined();
    if (!step) throw new Error("producer step missing");
    const marker = "      - name: Check formatting";
    expect(text.indexOf(marker)).toBeGreaterThanOrEqual(0);
    write(root, action, text.replace(step, "").replace(marker, step + marker));
    expect(inspectPlaywrightRoute(root).macosCiRegistered).toBe(false);
  });

  test("macOS producer registration requires its action invocation", () => {
    const root = fixture();
    const workflowPath = path.join(root, ".github/workflows/test-and-build.yml");
    const workflow = fs.readFileSync(workflowPath, "utf8");
    const step = "      - uses: ./.github/actions/native-checks";
    const withoutProducer = workflow.replace(
      /^ {6}- uses: \.\/\.github\/actions\/native-checks\n(?: {8}.+\n)+/m,
      "",
    );
    expect(workflow.split(step)).toHaveLength(2);
    expect(withoutProducer).not.toContain(step);
    write(root, ".github/workflows/test-and-build.yml", withoutProducer);
    const route = inspectPlaywrightRoute(root);
    expect(route.macosCiRegistered).toBe(false);
    expect(route.issues.map((issue) => issue.code)).toContain(
      "playwright-macos-registration-unverified",
    );
  });

  test.each([
    "SVG tspan boundaries preserve within-span kerning with a bundled font",
    "Chrome innerHTML parses unbound xlink before strict SVG capture sizing",
    "strict raster sizing preserves SVG markup and resolves percentage width from the viewBox",
    "SVG circle and ellipse bounds use browser float32 geometry",
    "paint projection evaluates actual candidate pixels",
    "keeps the color-only candidate exact while changing RGB and preserving SVG bytes",
    "rejects a candidate with a missing label",
    "rejects a candidate with a missing edge",
    "keeps the neutral geometry raster exact",
    "same mapping",
    "source maps to different targets",
    "targets map from different sources",
  ])("Playwright geometry registration rejects a removed browser case: %s", (caseName) => {
    const root = fixture(),
      geometryPath = playwrightGeometryTestPath,
      actualSource = fs.readFileSync(path.resolve(import.meta.dir, "../..", geometryPath), "utf8");
    expect(actualSource.split(caseName)).toHaveLength(2);
    const mutated = actualSource.replace(caseName, "removed browser case");
    write(root, geometryPath, `${mutated}\nconst unusedCaseTitle = ${JSON.stringify(caseName)};\n`);
    const route = inspectPlaywrightRoute(root);
    expect(route.localRegistered).toBe(false);
    expect(route.ciRegistered).toBe(false);
    expect(route.issues.map((issue) => issue.code)).toContain("playwright-inputs-unverified");
  });

  test.each([
    ["missing", ""],
    ["Bun", "bun test ./scripts/html/feature-catalog_test.ts"],
    ["config override", "node node_modules/playwright/cli.js test --config other.ts"],
    ["filter", `${actualRecipeBody("browser-contract-test")} --grep never`],
    ["masked failure", `${actualRecipeBody("browser-contract-test")} || true`],
  ] as const)("Playwright registration rejects a %s runner recipe", (_label, command) => {
    const root = fixture();
    recipes(root, { "browser-contract-test": command });
    track(root);
    const route = inspectPlaywrightRoute(root);
    expect(route.localRegistered).toBe(false);
    expect(route.ciRegistered).toBe(false);
  });

  test.each(["local", "ci"] as const)(
    "Playwright registration rejects an omitted %s standard lane",
    (lane) => {
      const root = fixture();
      const standard = fixtureRecipeBodies()["check-standard"] ?? "";
      const omitted = standard.replace("just runtime-asset-script-test", "");
      recipes(root, {
        "check-standard": lane === "local" ? omitted : standard,
        "ci-standard": lane === "ci" ? omitted : standard,
      });
      write(
        root,
        ".github/workflows/check.yml",
        "jobs:\n  check:\n    steps:\n      - run: just ci-standard\n",
      );
      track(root);
      const route = inspectPlaywrightRoute(root);
      expect(lane === "local" ? route.localRegistered : route.ciRegistered).toBe(false);
      expect(route.issues.map((issue) => issue.code)).toContain(`unit-${lane}-missing`);
    },
  );
}
