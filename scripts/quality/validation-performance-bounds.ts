import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { inspectOwnedValidationContract } from "./owned-validation-contract";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import {
  performanceHarnessFixture,
  performanceHarnessRecipes,
  performanceManifest,
  performanceRoot,
} from "./validation-performance-recipe";
import { actualRecipeBody } from "./validation-recipe-headers";

export function validationPerformanceBounds(): void {
  test.each([
    [
      "profile forwarding omitted",
      'just performance-harness-lint "$retained_profile_arg"',
      "just performance-harness-lint",
    ],
    [
      "profile forwarding alias changed",
      'retained_profile_arg="$retained_profile"',
      'retained_profile_arg="forged"',
    ],
  ])(
    "root Clippy route rejects unsafe performance profile forwarding: %s",
    (_label, before, after) => {
      const root = performanceHarnessFixture();
      const actual = actualRecipeBody("lint");
      expect(actual).toContain(before);
      performanceHarnessRecipes(root, { lint: actual.replace(before, after) });
      expect(inspectOwnedValidationContract(root).issues).toContainEqual(
        expect.objectContaining({ code: "performance-harness-recipe-unverified", path: "lint" }),
      );
    },
  );

  test("standalone performance harness binds both owned Rust arms without executing coverage", () => {
    const root = performanceHarnessFixture();
    const manifest = Bun.TOML.parse(fs.readFileSync(path.join(root, performanceManifest), "utf8"));
    expect(manifest).toHaveProperty("profile", {
      dev: { debug: 1 },
      "krr-coverage": { inherits: "dev", debug: 0, incremental: false },
    });
    write(root, `${performanceRoot}/tests/arm.rs`, "#[test] fn arm() {}\n");
    track(root);
    const before = inspectOwnedValidationContract(root);
    expect(before.issues).toEqual([]);
    expect(before.standalonePerformanceHarness).toMatchObject({
      localCoverageRegistered: true,
      ciCoverageRegistered: true,
      verification: "not-executed",
    });
    expect(before.standalonePerformanceHarness?.inputPaths).toContain(
      `${performanceRoot}/tests/arm.rs`,
    );
    write(
      root,
      `${performanceRoot}/Cargo.lock`,
      `${fs.readFileSync(path.join(root, performanceRoot, "Cargo.lock"), "utf8")}\n# fingerprint change\n`,
    );
    expect(inspectOwnedValidationContract(root).sourceDigest).not.toBe(before.sourceDigest);
  });
}
