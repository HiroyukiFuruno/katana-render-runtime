import { expect, test } from "bun:test";
import path from "node:path";
import { inspectParserBodyOnloadRoute } from "./owned-validation-contract";
import { recipeBodies } from "./validation-fixture-commands";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { parserFixture } from "./validation-template-copy";

export function validationMoonCache(): void {
  test.each(["missing", "duplicate", "moved"] as const)(
    "dependency recipe tests must run once after the update command tests: %s",
    (variant) => {
      const root = parserFixture();
      const leaf = "runtime-asset-script-other-run";
      const original = actualRecipeBody(leaf);
      const token = " ./scripts/runtime-assets/depends-update-recipes_test.ts";
      const anchor = " ./scripts/runtime-assets/depends-update-all_test.ts";
      expect(original).toContain(anchor + token);
      const missing = original.replace(token, "");
      const changes = {
        missing,
        duplicate: original.replace(token, token + token),
        moved: missing.replace(anchor, token + anchor),
      };
      recipes(root, { [leaf]: changes[variant] });
      track(root);
      expect(inspectParserBodyOnloadRoute(root).binding.localTestRegistered).toBe(false);
    },
  );

  test.each(["valid", "duplicate", "partial", "changed", "missing-pairs"] as const)(
    "Draw.io capture registration accepts only the reviewed command block: %s",
    (variant) => {
      const root = parserFixture();
      const command =
        "bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/svg_capture_browser_test.ts";
      const original = actualRecipeBody("runtime-asset-script-other-run");
      const changes = {
        valid: original,
        duplicate: `${original}\n${command}`,
        partial: original.replace(command, ""),
        changed: original.replace(command, `${command} --only`),
        "missing-pairs": original.replace(
          "bun test --path-ignore-patterns 'tmp/**' ./scripts/drawio/reference-pairs_test.ts",
          "",
        ),
      };
      recipes(root, { "runtime-asset-script-other-run": changes[variant] });
      track(root);
      expect(inspectParserBodyOnloadRoute(root).binding.localTestRegistered).toBe(
        variant === "valid",
      );
    },
  );

  test("the actual repository binds only parser body-onload output to its producer and standard checks", () => {
    const report = inspectParserBodyOnloadRoute(path.resolve(import.meta.dir, "../.."));
    expect(
      report.issues
        .filter((issue) => issue.code.startsWith("parser-body-onload-"))
        .map((issue) => issue.code),
    ).toEqual([]);
    expect(report.binding).toMatchObject({
      path: "crates/katana-render-runtime/src/renderer/backends/html_runtime/parser_body_onload.js",
      canonical:
        "crates/katana-render-runtime/src/renderer/backends/html_runtime/parser_body_onload.ts",
      hostDeclaration:
        "crates/katana-render-runtime/src/renderer/backends/html_runtime/host_parser_onload.d.ts",
      producer: "scripts/runtime-bundles/parser-body-onload-generation.ts",
      unitTest: "scripts/runtime-bundles/parser-body-onload-generation.test.ts",
      producerVerified: true,
      biomeIncluded: true,
      canonicalTypeScope: true,
      producerTypeScope: true,
      outputTypeBoundary: "generated-from-strict-typescript",
      localCheckRegistered: true,
      ciCheckRegistered: true,
      localTestRegistered: true,
      ciTestRegistered: true,
      byteVerification: "not-executed",
    });
    expect(report.binding.outputSha256).toMatch(/^[a-f0-9]{64}$/);
    expect(report.binding.inputDigest).toMatch(/^[a-f0-9]{64}$/);
    expect(report.binding.inputPaths).toContain("package.json");
    expect(report.binding.inputPaths).toContain("bun.lock");
    expect(report.binding.inputPaths).toContain("Justfile");
  });

  test.each([
    ["local", "unit-test"],
    ["local", "root-test-and-coverage"],
    ["ci", "unit-test"],
    ["ci", "root-test-and-coverage"],
  ] as const)(
    "parser registration requires the command-bearing lane, not standalone %s %s",
    (lane, standalone) => {
      const root = parserFixture();
      const standard =
        "just runtime-bundle-check\n" +
        "just runtime-asset-script-other-run\n" +
        "just runtime-unused-script-regression-run";
      const laneBody = `just ${standalone}`;
      const unitBody = recipeBodies.unit;
      if (unitBody === undefined) throw new Error("missing unit fixture recipe");
      recipes(root, {
        [standalone]: unitBody,
        "check-standard": lane === "local" ? laneBody : standard,
        "ci-standard": lane === "ci" ? laneBody : standard,
      });
      write(
        root,
        ".github/workflows/check.yml",
        "jobs:\n  check:\n    steps:\n      - name: Check\n        run: just ci-standard\n",
      );
      track(root);

      const report = inspectParserBodyOnloadRoute(root);
      expect(report.binding).toMatchObject({
        localCheckRegistered: lane !== "local",
        ciCheckRegistered: lane !== "ci",
        localTestRegistered: lane !== "local",
        ciTestRegistered: lane !== "ci",
      });
    },
  );
}
