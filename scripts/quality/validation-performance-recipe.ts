import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { readRootJustfile } from "../html/harness-contract-graph";
import { inspectStandalonePerformanceRoute } from "./owned-validation-contract";
import { fixtureRecipeBodies } from "./validation-asset-recipes";
import { write } from "./validation-fixture-writer";
import { track } from "./validation-git-track";
import { recipes } from "./validation-recipe-headers";
import { actualRecipeBody } from "./validation-recipe-source";
import { fixture } from "./validation-template-copy";

export const performanceRoot = "scripts/html/performance-harness";

export const performanceManifest = `${performanceRoot}/Cargo.toml`;

export function performanceHarnessRecipes(
  root: string,
  overrides: Record<string, string> = {},
): void {
  const names = [
    "native-coverage-cache-key",
    "fmt-check",
    "lint",
    "coverage",
    "coverage-result-check",
    "root-test-and-coverage",
    "capacity-admission",
    "performance-harness-fmt-check",
    "performance-harness-lint",
    "performance-harness-coverage",
    "performance-harness-coverage-run",
  ];
  const commands = Object.fromEntries(names.map((name) => [name, actualRecipeBody(name, true)]));
  recipes(root, {
    ...commands,
    "check-standard": `${fixtureRecipeBodies()["check-standard"]}\njust fmt-check\njust coverage`,
    ...overrides,
  });
  const coverageTestOnlyRegex = String.raw`(^|[/\\])scripts[/\\]html[/\\]performance-harness[/\\]src[/\\]([^/\\]+[/\\])*[^/\\]+(_tests|_test_support)\.rs$`;
  const declarations = [
    "REPO_ROOT := justfile_directory()",
    'COVERAGE_MIN_LINES := env_var_or_default("COVERAGE_MIN_LINES", "100")',
    'COVERAGE_MAX_UNCOVERED_LINES := env_var_or_default("COVERAGE_MAX_UNCOVERED_LINES", "0")',
    `COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX := "${coverageTestOnlyRegex.replaceAll("\\", "\\\\")}"`,
  ];
  write(root, "Justfile", `${declarations.join("\n")}\n${readRootJustfile(root)}`);
}

export function performanceHarnessFixture(): string {
  const root = fixture();
  const actual = path.resolve(import.meta.dir, "../..");
  write(root, performanceManifest, fs.readFileSync(path.join(actual, performanceManifest), "utf8"));
  write(root, `${performanceRoot}/src/main.rs`, "fn main() {}\n");
  write(
    root,
    "scripts/build/cargo_capacity_guard.py",
    String.raw`# 固定CLI辺だけを検査するmetadata fixture。
COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX = (
    r"(^|[/\\])scripts[/\\]html[/\\]performance-harness[/\\]src[/\\]"
    r"([^/\\]+[/\\])*[^/\\]+(_tests|_test_support)\.rs$"
)
`,
  );
  for (const source of [
    "scripts/build/initialize_ci_capacity_state.py",
    "scripts/hooks/local_review_state.py",
    "scripts/hooks/local_review_lock.py",
    "scripts/hooks/run_locked_command.py",
    "scripts/release/native_nextest_root_coverage.py",
  ])
    write(root, source, fs.readFileSync(path.join(actual, source), "utf8"));
  write(
    root,
    `${performanceRoot}/Cargo.lock`,
    `version = 4
[[package]]
name = "krr-html-performance-harness"
version = "0.1.0"
dependencies = ["image", "katana-render-runtime 0.4.23", "katana-render-runtime 0.1.0", "url"]
[[package]]
name = "katana-render-runtime"
version = "0.4.23"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "${"a".repeat(64)}"
[[package]]
name = "katana-render-runtime"
version = "0.1.0"
dependencies = ["image", "url"]
[[package]]
name = "image"
version = "0.25.10"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "85ab80394333c02fe689eaf900ab500fbd0c2213da414687ebf995a65d5a6104"
[[package]]
name = "url"
version = "2.5.8"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "ff67a8a4397373c3ef660812acab3268222035010ab8680ec4215f38ba3d0eed"
`,
  );
  write(
    root,
    "Cargo.lock",
    `version = 4
[[package]]
name = "image"
version = "0.25.10"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "85ab80394333c02fe689eaf900ab500fbd0c2213da414687ebf995a65d5a6104"
[[package]]
name = "url"
version = "2.5.8"
source = "registry+https://github.com/rust-lang/crates.io-index"
checksum = "ff67a8a4397373c3ef660812acab3268222035010ab8680ec4215f38ba3d0eed"
`,
  );
  performanceHarnessRecipes(root);
  track(root);
  return root;
}

export function validationPerformanceRecipe(): void {
  test("root Clippy route retains only the canonical coverage profile", () => {
    const issues = inspectStandalonePerformanceRoute(performanceHarnessFixture()).issues;
    expect(issues).not.toContainEqual(
      expect.objectContaining({ code: "performance-harness-recipe-unverified", path: "lint" }),
    );
    expect(issues).not.toContainEqual(
      expect.objectContaining({
        code: "capacity-admission-unverified",
        path: "capacity-admission",
      }),
    );
  });

  test("performance Clippy requires admission after each arm", () => {
    const issues = inspectStandalonePerformanceRoute(performanceHarnessFixture()).issues;
    expect(issues).not.toContainEqual(
      expect.objectContaining({
        code: "performance-harness-recipe-unverified",
        path: "performance-harness-lint",
      }),
    );
  });
}
