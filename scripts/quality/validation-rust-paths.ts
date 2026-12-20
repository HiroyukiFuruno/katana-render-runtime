import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { write, writeJson } from "./validation-fixture-writer";
import { recipes } from "./validation-recipe-headers";
import { fixture } from "./validation-template-copy";

export function validationRustPaths(): void {
  test.each(["local", "ci"] as const)(
    "Moon fixture owner cannot register only one lane: %s",
    (lane) => {
      const root = fixture();
      const base = fixtureRecipeBodies()["check-standard"] ?? "";
      const ownerCall = "\njust runtime-asset-script-test";
      const localBody = lane === "local" ? base.replace(ownerCall, "") : base;
      const ciBody = lane === "ci" ? base.replace(ownerCall, "") : base;
      recipes(root, { "check-standard": localBody, "ci-standard": ciBody });
      write(
        root,
        ".github/workflows/check.yml",
        "jobs:\n  check:\n    steps:\n      - name: standard\n        run: just ci-standard\n",
      );
      const report = inspectOwnedValidationContract(root);
      const missingLane = lane === "local" ? "unit-local-missing" : "unit-ci-missing";
      expect(report.issues).toContainEqual(
        expect.objectContaining({
          code: missingLane,
          path: "tests/fixtures/quality-cache/moon-cache-subject.test.ts",
        }),
      );
    },
  );

  test("Moon fixture source bytes contribute to the owned contract fingerprint", () => {
    const root = fixture();
    const before = inspectOwnedValidationContract(root);
    const fixturePath = "tests/fixtures/quality-cache/moon-cache-subject.test.ts";
    write(
      root,
      fixturePath,
      `${fs.readFileSync(path.join(root, fixturePath), "utf8")}\n// changed\n`,
    );
    const after = inspectOwnedValidationContract(root);
    expect(after.moonCacheFixture.fixtureSha256).not.toBe(before.moonCacheFixture.fixtureSha256);
    expect(after.sourceDigest).not.toBe(before.sourceDigest);
  });

  test.each([
    ["noUnusedLocals", false],
    ["noUnusedLocals", undefined],
    ["noUnusedParameters", false],
    ["noUnusedParameters", undefined],
    ["useUnknownInCatchVariables", false],
    ["useUnknownInCatchVariables", undefined],
  ] as const)("strict TypeScript project rejects weakened %s=%s", (option, value) => {
    const root = fixture();
    const compilerOptions: Record<string, unknown> = {
      strict: true,
      noUnusedLocals: true,
      noUnusedParameters: true,
      useUnknownInCatchVariables: true,
      lib: ["es2024"],
      allowJs: true,
      checkJs: true,
    };
    if (value === undefined) delete compilerOptions[option];
    else compilerOptions[option] = value;
    writeJson(root, "tsconfig.json", {
      compilerOptions,
      include: ["scripts/**/*.ts", "scripts/**/*.js", "tests/fixtures/quality-cache/*.ts"],
    });
    const report = inspectOwnedValidationContract(root);
    expect(report.issues).toContainEqual(
      expect.objectContaining({
        code: "type-project-strict-check-missing",
        path: "tsconfig.json",
        detail: option,
      }),
    );
  });
}
