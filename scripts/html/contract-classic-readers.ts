import { expect, test } from "bun:test";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import {
  createContractRead,
  inspectNativeWidthHashRoute,
  NATIVE_WIDTH_HASH_INPUTS,
} from "../quality/owned-validation-contract";
import { withModulePackage } from "./contract-base-fixtures";
import { classicFactsCaller } from "./contract-classic-fixtures";
import { mathjaxFactsReferences } from "./contract-mathjax-fixtures";
import { justRecipes } from "./harness-contract-graph";

export function contractClassicReaders(): void {
  test("registered production Classic reader requires its canonical test tail", () => {
    withModulePackage((root) => {
      const actualRoot = path.resolve(import.meta.dir, "../..");
      const authorityPaths = [
        "package.json",
        "biome.json",
        "tsconfig.json",
        "scripts/html/harness-contract-policy.json",
        "scripts/hooks/run_parallel_checks.py",
        "scripts/hooks/full_check_admission.py",
        "scripts/html/harness-contract-cli.ts",
        ".github/workflows/test-and-build.yml",
        ".moon/workspace.yml",
        "moon.yml",
        "scripts/build/cargo_capacity_guard.py",
        classicFactsCaller,
        "scripts/runtime-bundles/runtime-unused-rust-classic_test.ts",
        "scripts/html/playwright.macos.config.ts",
        "scripts/html/playwright-config-base.ts",
        "scripts/mermaid/official_raw_producer_macos_browser_test.ts",
      ];
      for (const name of new Set([...NATIVE_WIDTH_HASH_INPUTS, ...authorityPaths])) {
        const destination = path.join(root, name);
        fs.mkdirSync(path.dirname(destination), { recursive: true });
        fs.copyFileSync(path.join(actualRoot, name), destination);
      }
      execFileSync("git", ["-C", root, "init", "--quiet"]);
      execFileSync("git", ["-C", root, "add", "."]);
      const baseline = inspectNativeWidthHashRoute(root);
      expect(baseline.facts).toMatchObject({
        factRecipeVerified: true,
        testCommandVerified: true,
        localCheckRegistered: true,
        ciCheckRegistered: true,
      });
      const before = fs.readFileSync(path.join(root, "Justfile"), "utf8");
      const tail = " ./scripts/runtime-bundles/runtime-unused-rust-classic_test.ts";
      const compatibilityBody = justRecipes(before).get("runtime-unused-script-regression-run");
      if (!compatibilityBody) throw new Error("compatibility recipe missing");
      expect(compatibilityBody.split(tail)).toHaveLength(2);
      const changedCompatibilityBody = compatibilityBody.replace(tail, "");
      fs.writeFileSync(
        path.join(root, "Justfile"),
        before.replace(compatibilityBody, changedCompatibilityBody),
      );
      const removed = inspectNativeWidthHashRoute(root);
      expect(removed.issues.map((issue) => issue.code)).toContain(
        "rust-classic-script-test-unregistered",
      );
      expect(removed.facts).toMatchObject({
        factRecipeVerified: true,
        testCommandVerified: false,
        localCheckRegistered: false,
        ciCheckRegistered: false,
        nativeExecutionVerified: false,
        performanceVerified: false,
      });
      const receiptPath = process.env.KRR_CLASSIC_TAIL_REGRESSION_RECEIPT;
      if (receiptPath) {
        const paths = [...new Set([...NATIVE_WIDTH_HASH_INPUTS, ...authorityPaths])];
        fs.writeFileSync(
          receiptPath,
          JSON.stringify(
            {
              fixtureKind: "actual copied source and real Git index; static registration only",
              fixtureAuthorityCount: paths.length,
              sourcePins: paths.map((name) => ({
                path: name,
                sha256: createHash("sha256")
                  .update(fs.readFileSync(path.join(root, name)))
                  .digest("hex"),
              })),
              baselineFacts: baseline.facts,
              removedTailFacts: removed.facts,
              removedTailIssues: removed.issues.filter(
                (issue) =>
                  issue.code.startsWith("native-width-hash-") ||
                  issue.code === "rust-classic-script-test-unregistered",
              ),
              nativeExecutionVerified: false,
              consumerClosureVerified: false,
            },
            null,
            2,
          ),
        );
      }
    });
  });

  test("normal metadata readers do not retain source across inspections", () => {
    withModulePackage((root) => {
      const firstRead = createContractRead(root);
      expect(firstRead("data/helper.ts")).toContain("data = true");
      fs.writeFileSync(path.join(root, "data/helper.ts"), "export const fresh = true;");
      const secondRead = createContractRead(root);
      expect(secondRead("data/helper.ts")).toContain("fresh = true");
    });
  });

  test("the actual repository restores NativeWidth registration with both facts readers", () => {
    expect(mathjaxFactsReferences()).not.toContain("!unresolved-executable");
    const report = inspectNativeWidthHashRoute(path.resolve(import.meta.dir, "../.."));
    expect(report.facts).toMatchObject({
      factRecipeVerified: true,
      testCommandVerified: true,
      localCheckRegistered: true,
      ciCheckRegistered: true,
      nativeExecutionVerified: false,
      performanceVerified: false,
    });
    expect(report.issues).toEqual([]);
  });
}
