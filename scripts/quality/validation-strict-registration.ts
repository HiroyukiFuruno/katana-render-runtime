import { beforeAll, describe, expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { sourceCode } from "../html/harness-contract-graph";
import {
  inspectMathJaxUnusedAuditRoute,
  inspectNativeWidthHashRoute,
} from "./owned-validation-contract";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { strictUnusedRegistrationFixture } from "./validation-strict-fixture";
import { strictRegistrationMutations } from "./validation-strict-mutators";
import { nativeWidthHashFixture } from "./validation-width-fixture";

export function validationStrictRegistration(): void {
  describe("official strict registration mutations", () => {
    beforeAll(() => {
      const root = strictUnusedRegistrationFixture();
      expect(inspectMathJaxUnusedAuditRoute(root).binding.inputSelectionVerified).toBe(true);
    });

    test.each(strictRegistrationMutations)(
      "official strict registration rejects %s",
      (_kind, name, before, after) => {
        const root = strictUnusedRegistrationFixture();
        const source = fs.readFileSync(path.join(root, name), "utf8");
        expect(source).toContain(before);
        write(root, name, source.replace(before, after));
        track(root);
        const report = inspectMathJaxUnusedAuditRoute(root);
        expect(report.binding.inputSelectionVerified).toBe(false);
        expect(report.binding.standardLocalCheckRegistered).toBe(false);
        expect(report.binding.standardCiCheckRegistered).toBe(false);
        expect(report.issues.map((issue) => issue.code)).toContain(
          "mathjax-unused-input-selection-unverified",
        );
      },
    );
  });

  test.each([
    "scripts/mermaid/official-renderer-asset-inputs.ts",
    "scripts/mermaid/strict-svg-external-images.ts",
    "scripts/runtime-bundles/runtime-unused-check_test.ts",
  ])("official strict registration rejects omitted physical owned input %s", (name) => {
    const root = strictUnusedRegistrationFixture();
    expect(inspectMathJaxUnusedAuditRoute(root).binding.standardLocalCheckRegistered).toBe(true);
    fs.unlinkSync(path.join(root, name));
    track(root);
    const report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.inputSelectionVerified).toBe(false);
    expect(report.binding.standardLocalCheckRegistered).toBe(false);
    expect(report.binding.standardCiCheckRegistered).toBe(false);
    expect(report.issues).toContainEqual({
      code: "mathjax-unused-input-missing",
      path: name,
      detail: "",
    });
  });

  test("official strict registration rejects omitted focused test registration", () => {
    const root = strictUnusedRegistrationFixture();
    expect(inspectMathJaxUnusedAuditRoute(root).binding.standardLocalCheckRegistered).toBe(true);
    const recipe = actualRecipeBody("runtime-unused-script-regression-run");
    const focusedTest = " ./scripts/runtime-bundles/runtime-unused-check_test.ts";
    expect(recipe).toContain(focusedTest);
    recipes(root, {
      "runtime-unused-script-regression-run": recipe.replace(focusedTest, ""),
    });
    track(root);
    const report = inspectMathJaxUnusedAuditRoute(root);
    expect(report.binding.inputSelectionVerified).toBe(false);
    expect(report.binding.standardLocalCheckRegistered).toBe(false);
    expect(report.binding.standardCiCheckRegistered).toBe(false);
  });

  test.each(["  return {} as NativeWidthHashFacts;\n", '  throw new Error("dead spawn");\n'])(
    "NativeWidth owner rejects a terminal statement before the actual producer %s",
    (prefix) => {
      const root = nativeWidthHashFixture(),
        name = "scripts/runtime-bundles/runtime-unused-native-width-hash.ts";
      const baseline = inspectNativeWidthHashRoute(root);
      expect(baseline.facts).toMatchObject({
        factRecipeVerified: true,
        testCommandVerified: true,
        localCheckRegistered: true,
        ciCheckRegistered: true,
      });
      const original = fs.readFileSync(path.join(root, name), "utf8");
      const changed = original.replace(
        "  const child = Bun.spawnSync(",
        `${prefix}  const child = Bun.spawnSync(`,
      );
      expect(changed).not.toBe(original);
      write(root, name, changed);
      track(root);
      expect(
        sourceCode(changed, {
          name,
          read: (input) =>
            fs.existsSync(path.join(root, input))
              ? fs.readFileSync(path.join(root, input), "utf8")
              : undefined,
        }),
      ).toContain("!unresolved-executable");
      const report = inspectNativeWidthHashRoute(root);
      expect(report.facts).toMatchObject({
        factRecipeVerified: false,
        testCommandVerified: false,
        localCheckRegistered: false,
        ciCheckRegistered: false,
        nativeExecutionVerified: false,
        performanceVerified: false,
      });
      expect(report.issues.map((issue) => issue.code)).toContain(
        "native-width-hash-process-route-unverified",
      );
    },
  );
}
