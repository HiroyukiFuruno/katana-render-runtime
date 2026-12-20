import type { ContractContext } from "./owned-context";
import {
  PERFORMANCE_ARMS,
  PERFORMANCE_CLIPPY_DENY,
  PERFORMANCE_COVERAGE_RUN_RECIPE,
  PERFORMANCE_COVERAGE_WRAPPER,
  PERFORMANCE_MANIFEST,
  PERFORMANCE_RECIPES,
} from "./owned-input-paths";
import { localCoverageCommand, performanceCoverageCommands } from "./owned-rust-workspace";

function rootLintRecipeLines(context: ContractContext): string[] {
  return (context.recipes.get("lint") ?? "")
    .split("\n")
    .map((line) => line.trim().replace(/^@/, ""))
    .filter(Boolean);
}
function expectedRootLintRecipeLines(): string[] {
  const deny = PERFORMANCE_CLIPPY_DENY.map((name) => `-D ${name}`).join(" ");
  return [
    "set -euo pipefail; \\",
    'retained_profile="{{REPO_ROOT}}/target/llvm-cov-target/krr-coverage"; \\',
    'retained_profile_arg=""; \\',
    "retained_args=(); \\",
    'if [[ -d "$retained_profile" && ! -L "$retained_profile" ]]; then \\',
    'retained_args=(--retain-profile "$retained_profile"); \\',
    'retained_profile_arg="$retained_profile"; \\',
    "fi; \\",
    "just capacity-admission; \\",
    `RUSTFLAGS="-D warnings" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" python3 scripts/build/cargo_capacity_guard.py \${retained_args[@]+"\${retained_args[@]}"} --check-domain root -- {{CARGO}} clippy -j {{JOBS}} --workspace --all-targets --all-features -- ${deny}; \\`,
    "just capacity-admission; \\",
    'just performance-harness-lint "$retained_profile_arg"',
  ];
}
export function expectedCapacityAdmissionRecipeLines(): string[] {
  return [
    "@set -euo pipefail; \\",
    'retained_profile="{{REPO_ROOT}}/target/llvm-cov-target/krr-coverage"; \\',
    "retained_args=(); \\",
    'if [[ -d "$retained_profile" && ! -L "$retained_profile" ]]; then \\',
    'retained_args=(--retain-profile "$retained_profile"); \\',
    "fi; \\",
    `if [[ ! -e "{{REPO_ROOT}}/tmp/.cargo-capacity-guard-v2.json" ]]; then \\`,
    'python3 scripts/build/initialize_ci_capacity_state.py --root "{{REPO_ROOT}}" --repository-reference >&2; \\',
    "fi; \\",
    `python3 scripts/build/cargo_capacity_guard.py --root "{{REPO_ROOT}}" --target "{{REPO_ROOT}}/target" --state "{{REPO_ROOT}}/tmp/.cargo-capacity-guard-v2.json" --require-capacity --print-json \${retained_args[@]+"\${retained_args[@]}"}`,
  ];
}
export function rootLintCargoCommand(context: ContractContext): string | undefined {
  const actual = rootLintRecipeLines(context);
  const expected = expectedRootLintRecipeLines();
  return actual.length === expected.length &&
    actual.every((line, index) => line === expected[index])
    ? actual[9]
    : undefined;
}
export function performanceRecipeCommands(): Record<string, string[]> {
  const deny = PERFORMANCE_CLIPPY_DENY.map((name) => `-D ${name}`).join(" ");
  return {
    "native-coverage-cache-key": [
      "just plantuml-install >&2",
      'CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-key --producer {{quote(producer)}} --moon-fingerprint',
    ],
    [PERFORMANCE_RECIPES.format]: [
      `{{CARGO}} fmt --manifest-path ${PERFORMANCE_MANIFEST} --all -- --check`,
    ],
    [PERFORMANCE_RECIPES.lint]: [
      "@set -euo pipefail; \\",
      "retained_args=(); \\",
      "if [[ -n {{quote(retained_profile)}} ]]; then retained_args=(--retain-profile {{quote(retained_profile)}}); fi; \\",
      `RUSTFLAGS="-D warnings" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" python3 scripts/build/cargo_capacity_guard.py \${retained_args[@]+"\${retained_args[@]}"} --check-domain performance-baseline -- {{CARGO}} clippy -j {{JOBS}} --manifest-path ${PERFORMANCE_MANIFEST} --all-targets --no-default-features --features baseline --locked -- ${deny}; \\`,
      "just capacity-admission; \\",
      `RUSTFLAGS="-D warnings" CARGO_TARGET_DIR="{{REPO_ROOT}}/target" python3 scripts/build/cargo_capacity_guard.py \${retained_args[@]+"\${retained_args[@]}"} --check-domain performance-candidate -- {{CARGO}} clippy -j {{JOBS}} --manifest-path ${PERFORMANCE_MANIFEST} --all-targets --no-default-features --features candidate --locked -- ${deny}; \\`,
      "just capacity-admission",
    ],
    [PERFORMANCE_RECIPES.coverage]: [PERFORMANCE_COVERAGE_WRAPPER],
    [PERFORMANCE_COVERAGE_RUN_RECIPE]: [
      'mkdir -p "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage"',
      localCoverageCommand("performance", "begin"),
      ...PERFORMANCE_ARMS.flatMap(performanceCoverageCommands),
      localCoverageCommand("performance", "finish"),
      localCoverageCommand("performance", "validate"),
    ],
    "fmt-check": [
      "{{CARGO}} fmt --all -- --check",
      "rustfmt --edition 2024 --check {{OWNED_SVG_TEST_ROOTS}}",
      `just ${PERFORMANCE_RECIPES.format}`,
    ],
    coverage: [
      `just ${PERFORMANCE_RECIPES.coverage}`,
      "just root-test-and-coverage",
      "just coverage-result-check",
    ],
    "coverage-result-check": [
      'python3 scripts/release/native_coverage_local_aggregate.py --repo "{{REPO_ROOT}}"',
    ],
    "root-test-and-coverage": [
      "just plantuml-install",
      'CARGO={{quote(CARGO)}} CARGO_BUILD_JOBS={{quote(JOBS)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_nextest_root_coverage.py --repo "{{REPO_ROOT}}"',
    ],
  };
}
export function exactPerformanceRecipe(
  context: ContractContext,
  recipe: string,
  expected: string[],
): boolean {
  const lines = (context.recipes.get(recipe) ?? "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  return lines.length === expected.length && lines.every((line, index) => line === expected[index]);
}
