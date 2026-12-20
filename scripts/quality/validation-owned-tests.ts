import { expect, test } from "bun:test";
import path from "node:path";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { recipeBodies, sources } from "./validation-fixture-commands";
import { write, writeJson } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { codes } from "./validation-inventory-issues";
import { recipes } from "./validation-recipe-headers";
import { fixture } from "./validation-template-copy";

export function validationOwnedTests(): void {
  test.each(["relative", "absolute"] as const)(
    "nonstandard Bun %s selection and nested Python package",
    (kind) => {
      const root = fixture();
      write(root, "scripts/custom.ts", sources["scripts/tool_test.ts"]);
      write(root, "scripts/nested/tool_test.py", sources["scripts/tool_test.py"]);
      track(root);
      const missingBeforeRegistration = codes(root);
      expect(missingBeforeRegistration).toContain("unit-local-missing:scripts/custom.ts");
      expect(missingBeforeRegistration).toContain("unit-ci-missing:scripts/nested/tool_test.py");
      const selected =
        kind === "relative" ? "./scripts/custom.ts" : path.join(root, "scripts/custom.ts");
      recipes(root, { unit: `${recipeBodies.unit}\nbun test ${selected}` });
      write(root, "scripts/nested/__init__.py", "");
      track(root);
      const missingAfterRegistration = codes(root);
      expect(missingAfterRegistration).not.toContain("unit-local-missing:scripts/custom.ts");
      expect(missingAfterRegistration).not.toContain("unit-ci-missing:scripts/nested/tool_test.py");
    },
  );

  test("stale static includes are diagnosed even when other patterns cover current files", () => {
    const root = fixture();
    writeJson(root, "biome.json", {
      files: { includes: ["scripts/**", "crates/old-name/**/*.ts"] },
    });
    writeJson(root, "tsconfig.json", {
      compilerOptions: { strict: true, allowJs: true, checkJs: true },
      include: ["scripts/**/*.ts", "scripts/**/*.js", "crates/old-name/**/*.ts"],
    });
    const report = inspectOwnedValidationContract(root);
    expect(
      report.issues
        .filter((row) => row.code === "stale-static-include")
        .map((row) => row.path)
        .sort(),
    ).toEqual(["biome.json", "tsconfig.json"]);
  });

  test.each(["", " --failfast"] as const)(
    "whole Bun discovery and Python unittest discovery%s retain actual units",
    (failfast) => {
      const root = fixture();
      recipes(root, {
        unit: `bun test ./\nrtk proxy python3 -m unittest discover -s scripts -p '*_test.py'${failfast}`,
      });
      const report = inspectOwnedValidationContract(root);
      expect(report.units.python).toContain("scripts/tool_test.py");
      expect(
        report.issues.filter(
          (issue) =>
            ["unit-local-missing", "unit-ci-missing"].includes(issue.code) &&
            issue.path === "scripts/tool_test.py",
        ),
      ).toEqual([]);
    },
  );

  test.each([
    [
      "duplicate failfast",
      "python3 -m unittest discover -s scripts -p '*_test.py' --failfast --failfast",
    ],
    [
      "narrowed discovery root",
      "python3 -m unittest discover -s scripts/quality -p '*_test.py' --failfast",
    ],
    [
      "test-name filter",
      "python3 -m unittest discover -s scripts -p '*_test.py' --failfast -k test_value",
    ],
    [
      "unknown option",
      "python3 -m unittest discover -s scripts -p '*_test.py' --failfast --unknown-option",
    ],
    [
      "conditional discovery",
      "if false; then\npython3 -m unittest discover -s scripts -p '*_test.py' --failfast;\nfi",
    ],
  ] as const)("Python discovery rejects %s as unit coverage", (_label, body) => {
    const root = fixture();
    recipes(root, { unit: body });
    expect(codes(root)).toContain("unit-local-missing:scripts/tool_test.py");
  });

  test.each([
    "automation_release_test_cases",
    "automation_release_test_identity",
    "runtime_script_fingerprint_files",
    "runtime_script_fingerprint_git",
  ])("release Python reuse requires the tracked suite runner and exact recipe for %s", (name) => {
    const root = fixture();
    const unit = "scripts/release/cache_scope_test.py";
    write(
      root,
      unit,
      "import unittest\nclass TestScope(unittest.TestCase):\n    def test_scope(self):\n        self.assertTrue(True)\n",
    );
    recipes(root, {
      unit: "bun test ./",
      "check-standard": `${recipeBodies["check-standard"]}\njust automation-contract-test`,
    });
    track(root);
    expect(codes(root)).not.toContain(`unit-local-missing:${unit}`);
    write(root, `scripts/release/${name}.py`, "raise SystemExit(0)\n");
    expect(codes(root)).toContain(`unit-local-missing:${unit}`);
  });
}
