import { expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { fixtures } from "./validation-fixture-state";
import { write } from "./validation-fixture-writer";
import { codes } from "./validation-inventory-issues";
import {
  performanceHarnessFixture,
  performanceHarnessRecipes,
  performanceManifest,
  performanceRoot,
} from "./validation-performance-recipe";
import { actualRecipeBody } from "./validation-recipe-headers";

export function validationPerformanceDependencies(): void {
  test.each(["echo ", "if false; then ", "-"])(
    "standalone performance fixed recipe rejects unsupported prefix %s",
    (prefix) => {
      const root = performanceHarnessFixture();
      performanceHarnessRecipes(root, {
        "performance-harness-fmt-check": prefix + actualRecipeBody("performance-harness-fmt-check"),
      });
      expect(codes(root)).toContain(
        "performance-harness-recipe-unverified:performance-harness-fmt-check",
      );
    },
  );

  test.each(["local", "ci"])(
    "standalone performance coverage remains NG without %s registration",
    (lane) => {
      const root = performanceHarnessFixture();
      if (lane === "local") {
        const standard = fixtureRecipeBodies()["check-standard"];
        if (standard === undefined) throw new Error("missing standard fixture recipe");
        performanceHarnessRecipes(root, { "check-standard": standard });
      } else {
        write(
          root,
          ".github/workflows/check.yml",
          "jobs:\n  check:\n    steps:\n      - run: just lint\n",
        );
      }
      expect(codes(root)).toContain(
        "performance-harness-recipe-unregistered:performance-harness-coverage",
      );
    },
  );

  test("standalone performance detects direct CI root-format bypass", () => {
    const root = performanceHarnessFixture();
    write(
      root,
      ".github/workflows/check.yml",
      "jobs:\n  check:\n    steps:\n      - run: just check-standard\n      - run: cargo fmt --all -- --check\n",
    );
    expect(codes(root)).toContain(
      "performance-harness-ci-format-bypass:.github/workflows/check.yml",
    );
  });

  test.each(["missing", "symlink"])(
    "standalone performance authority fails closed for %s lock",
    (mode) => {
      const root = performanceHarnessFixture();
      const name = `${performanceRoot}/Cargo.lock`;
      const file = path.join(root, name);
      fs.unlinkSync(file);
      if (mode === "symlink") {
        const outside = fs.realpathSync(
          fs.mkdtempSync(path.join(os.tmpdir(), "krr-performance-lock-")),
        );
        fixtures.push(outside);
        write(outside, "Cargo.lock", "version = 4\n");
        fs.symlinkSync(path.join(outside, "Cargo.lock"), file);
      }
      expect(codes(root)).toContain(`performance-harness-input-unsafe:${name}`);
    },
  );

  test("standalone performance cannot be merged into the root workspace", () => {
    const root = performanceHarnessFixture();
    write(
      root,
      "Cargo.toml",
      `[workspace]\nmembers = ["crates/demo", "crates/katana-render-runtime", "${performanceRoot}"]\n`,
    );
    expect(codes(root)).toContain(`performance-harness-workspace-merged:${performanceManifest}`);
  });

  test.each(["||", "&&", ";", "\n"])(
    "standalone performance fixed recipe rejects shell control %s",
    (operator) => {
      const root = performanceHarnessFixture();
      const recipe = "performance-harness-coverage";
      const original = actualRecipeBody(recipe);
      const before = "python3 scripts/hooks/run_locked_command.py --performance-coverage";
      expect(original).toContain(before);
      const mutated = original.replace(before, `${before} ${operator} echo bypass`);
      expect(mutated).not.toBe(original);
      performanceHarnessRecipes(root, {
        [recipe]: mutated,
      });
      expect(codes(root)).toContain(`performance-harness-recipe-unverified:${recipe}`);
    },
  );

  test.each([
    ["public bypass", "just performance-harness-coverage-run"],
    ["wrong mode", "python3 scripts/hooks/run_locked_command.py --protect-root-producer"],
    [
      "missing producer environment",
      "python3 scripts/hooks/run_locked_command.py --performance-coverage",
    ],
  ])("standalone performance coverage wrapper rejects %s", (_name, body) => {
    const root = performanceHarnessFixture();
    performanceHarnessRecipes(root, { "performance-harness-coverage": body });
    expect(codes(root)).toContain(
      "performance-harness-recipe-unverified:performance-harness-coverage",
    );
  });

  test.each([
    ["begin", "local-begin --producer performance"],
    ["baseline arm", "--coverage-collection-domain performance-baseline"],
    ["candidate arm", "--coverage-collection-domain performance-candidate"],
    ["finish", "local-collect-finish"],
    ["validate", "local-collection-validate --producer performance"],
  ])("standalone performance coverage run requires its %s step", (_name, step) => {
    const root = performanceHarnessFixture();
    const recipe = "performance-harness-coverage-run";
    const original = actualRecipeBody(recipe);
    expect(original).toContain(step);
    const mutated = original.replace(step, "missing-step");
    expect(mutated).not.toBe(original);
    performanceHarnessRecipes(root, { [recipe]: mutated });
    expect(codes(root)).toContain(`performance-harness-recipe-unverified:${recipe}`);
  });
}
