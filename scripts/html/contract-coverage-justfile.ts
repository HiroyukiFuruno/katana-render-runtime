import fs from "node:fs";
import path from "node:path";
import {
  justRecipes,
  RUNTIME_QUALITY_LEAVES,
  RUNTIME_UNUSED_LEAF_IDS,
} from "./harness-contract-graph";

export function coverageFixtureJustfile(base: string): string {
  const actualJustfile = fs.readFileSync(path.join(import.meta.dir, "../../Justfile"), "utf8");
  const actualRecipes = justRecipes(actualJustfile);
  const actualLines = actualJustfile.split(/\r?\n/u);
  const factsDefinitionKeys = [
    "set shell",
    "REPO_ROOT",
    "RTK",
    "RTK_PROXY_CMD",
    "CARGO",
    "CARGO_BUILD",
  ] as const;
  const isDefinition = (line: string, key: (typeof factsDefinitionKeys)[number]): boolean => {
    if (key === "set shell") return line.startsWith("set shell :=");
    if (key === "CARGO") return line.startsWith("CARGO :=") || line.startsWith("export CARGO :=");
    return line.startsWith(`${key} :=`);
  };
  const factsDefinitions = factsDefinitionKeys.map((key) => {
    const matching = actualLines.filter((line) => isDefinition(line, key));
    const [line] = matching;
    if (
      matching.length !== 1 ||
      line === undefined ||
      (key === "CARGO" && !line.startsWith("export CARGO :="))
    )
      throw new Error(`current facts definition missing: ${key}`);
    return line;
  });
  const baseLines = base.split(/\r?\n/u);
  for (const [index, key] of factsDefinitionKeys.entries()) {
    const matching = baseLines.filter((line) => isDefinition(line, key));
    if (matching.length > 1 || (matching.length === 1 && matching[0] !== factsDefinitions[index]))
      throw new Error(`coverage fixture facts definition mismatch: ${key}`);
  }
  const missingFactsDefinitions = factsDefinitions.filter((line) => !baseLines.includes(line));
  const actualHeaders = new Map(
    [...actualJustfile.matchAll(/^([\w-]+(?:\s+[^:]*)?):/gm)].map((match) => [
      match[1]?.split(/\s+/, 1)[0] ?? "",
      match[1] ?? "",
    ]),
  );
  const runtimeRecipeNames = [
    "automation-contract-test",
    "automation-hooks-test",
    "automation-performance-bootstrap-test",
    "automation-quality-test",
    "automation-mermaid-test",
    "automation-validation-timing-test",
    "runtime-asset-script-aggregate-run",
    "runtime-asset-script-test",
    "capacity-admission",
    "rust-facts-host-build",
    "rust-facts-host-metadata",
    "mathjax-owned-evidence",
    "rust-facts-host-prebuild",
    "runtime-asset-script-preflight-run",
    "runtime-classic-generation-evidence",
    "runtime-asset-script-other-run",
    "runtime-unused-script-regression-run",
    "runtime-unused-script-final-verify-run",
    "runtime-script-cas-diagnostic",
    "runtime-script-cas-diagnostic-owned-run",
    "runtime-script-cas-diagnostic-run",
    "runtime-unused-script-producer-run",
    "runtime-unused-script-verify-run",
    "runtime-unused-script-cache-key",
    "native-width-hash-facts",
    "native-width-classic-facts",
    "mermaid-classic-script-facts",
    "mathjax-consumer-facts",
    ...RUNTIME_UNUSED_LEAF_IDS.map((id) => `${id}-run`),
    ...RUNTIME_QUALITY_LEAVES.map(([id]) => `${id}-run`),
  ];
  const runtimeRecipes = runtimeRecipeNames.map((name) => {
    const body = actualRecipes.get(name);
    const header = actualHeaders.get(name);
    if (body === undefined || header === undefined)
      throw new Error(`current runtime recipe missing: ${name}`);
    return `${header}:\n${body
      .split("\n")
      .map((line) => `    ${line}`)
      .join("\n")}`;
  });
  return `${missingFactsDefinitions.join("\n")}${missingFactsDefinitions.length > 0 ? "\n" : ""}${base}
COVERAGE_MIN_LINES := env_var_or_default("COVERAGE_MIN_LINES", "100")
COVERAGE_MAX_UNCOVERED_LINES := env_var_or_default("COVERAGE_MAX_UNCOVERED_LINES", "0")
COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX := "(^|[/\\\\])scripts[/\\\\]html[/\\\\]performance-harness[/\\\\]src[/\\\\]([^/\\\\]+[/\\\\])*[^/\\\\]+(_tests|_test_support)\\.rs$"
${runtimeRecipes.join("\n")}
native-coverage-cache-key producer:
    just plantuml-install >&2
    CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-key --producer {{quote(producer)}} --moon-fingerprint
root-test-and-coverage: plantuml-install
    CARGO={{quote(CARGO)}} CARGO_BUILD_JOBS={{quote(JOBS)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_nextest_root_coverage.py --repo "{{REPO_ROOT}}"
performance-harness-coverage:
    CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/hooks/run_locked_command.py --performance-coverage
[private]
performance-harness-coverage-run:
    mkdir -p "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage"
    python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-begin --producer performance
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-baseline" python3 scripts/build/cargo_capacity_guard.py --coverage-domain performance-baseline -- {{CARGO}} llvm-cov clean --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --locked
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-baseline" python3 scripts/build/cargo_capacity_guard.py --coverage-collection-domain performance-baseline -- {{CARGO}} llvm-cov --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --all-targets --no-default-features --features baseline --locked --profile krr-coverage --ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json --output-path "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage/baseline.json"{{TEST_THREAD_ARGS}}
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-candidate" python3 scripts/build/cargo_capacity_guard.py --coverage-domain performance-candidate -- {{CARGO}} llvm-cov clean --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --locked
    CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-candidate" python3 scripts/build/cargo_capacity_guard.py --coverage-collection-domain performance-candidate -- {{CARGO}} llvm-cov --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --all-targets --no-default-features --features candidate --locked --profile krr-coverage --ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}} --json --output-path "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage/candidate.json"{{TEST_THREAD_ARGS}}
    python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collect-finish --producer performance --producer-exit 0
    python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collection-validate --producer performance
coverage-result-check:
    python3 scripts/release/native_coverage_local_aggregate.py --repo "{{REPO_ROOT}}"
`;
}
