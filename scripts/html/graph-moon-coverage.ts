import type { ContractPolicy } from "./graph-foundation";
import {
  moonAutomationContractGraphVerified,
  moonRuntimeUnusedGraphVerified,
} from "./graph-moon-runtime-graphs";
import { moonClosure } from "./graph-moon-validation";
import type { MoonTask } from "./graph-recipe-imports";

export function moonCoverageRecipesVerified(
  recipes: Map<string, string>,
  justfile: string,
  errors: string[],
): void {
  const root = recipes.get("root-test-and-coverage") ?? "";
  const performanceWrapper = recipes.get("performance-harness-coverage") ?? "";
  const performance = recipes.get("performance-harness-coverage-run") ?? "";
  const rootCommand =
    'CARGO={{quote(CARGO)}} CARGO_BUILD_JOBS={{quote(JOBS)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_nextest_root_coverage.py --repo "{{REPO_ROOT}}"';
  const performanceWrapperCommand =
    "CARGO={{quote(CARGO)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/hooks/run_locked_command.py --performance-coverage";
  const rootCommands = root
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const reportLines = (recipe: string) =>
    recipe
      .split("\n")
      .map((line) => line.trim())
      .filter((line) => line.includes(" llvm-cov ") && !line.includes(" llvm-cov clean "));
  const suffix = "{{TEST_THREAD_ARGS}}";
  const ignoreFilenameRegex =
    "--ignore-filename-regex {{quote(COVERAGE_TEST_ONLY_IGNORE_FILENAME_REGEX)}}";
  const performanceCommand = (variant: "baseline" | "candidate") =>
    `CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-${variant}" python3 scripts/build/cargo_capacity_guard.py --coverage-collection-domain performance-${variant} -- {{CARGO}} llvm-cov --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --all-targets --no-default-features --features ${variant} --locked --profile krr-coverage ${ignoreFilenameRegex} --json --output-path "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage/${variant}.json"` +
    suffix;
  const performanceCleanCommand = (variant: "baseline" | "candidate") =>
    `CARGO_TARGET_DIR="{{REPO_ROOT}}/target" CARGO_LLVM_COV_TARGET_DIR="{{REPO_ROOT}}/target/llvm-cov-performance-${variant}" python3 scripts/build/cargo_capacity_guard.py --coverage-domain performance-${variant} -- {{CARGO}} llvm-cov clean --manifest-path scripts/html/performance-harness/Cargo.toml --workspace --locked`;
  if (!/^COVERAGE_MIN_LINES := env_var_or_default\("COVERAGE_MIN_LINES", "100"\)$/m.test(justfile))
    errors.push("root coverage threshold default differs");
  if (
    !/^COVERAGE_MAX_UNCOVERED_LINES := env_var_or_default\("COVERAGE_MAX_UNCOVERED_LINES", "0"\)$/m.test(
      justfile,
    )
  )
    errors.push("root uncovered-line default differs");
  if (
    rootCommands.length !== 2 ||
    rootCommands[0] !== "just plantuml-install" ||
    rootCommands[1] !== rootCommand
  )
    errors.push("root combined coverage producer differs");
  const performanceReports = reportLines(performance);
  if (performanceWrapper.trim() !== performanceWrapperCommand)
    errors.push("performance coverage lock wrapper differs");
  if (!/^\[private\]\s*\nperformance-harness-coverage-run:/m.test(justfile))
    errors.push("performance coverage run recipe is not private");
  if (
    performanceReports.length !== 2 ||
    ![performanceCommand("baseline"), performanceCommand("candidate")].every((command) =>
      performanceReports.includes(command),
    )
  )
    errors.push("performance coverage arms differ");
  const performanceCommands = performance
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const expectedPerformanceCommands = [
    'mkdir -p "{{REPO_ROOT}}/tmp/quality/standalone-performance-coverage"',
    'python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-begin --producer performance',
    performanceCleanCommand("baseline"),
    performanceCommand("baseline"),
    performanceCleanCommand("candidate"),
    performanceCommand("candidate"),
    'python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collect-finish --producer performance --producer-exit 0',
    'python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collection-validate --producer performance',
  ];
  if (performanceCommands.join("\0") !== expectedPerformanceCommands.join("\0"))
    errors.push("performance coverage producer steps differ");
  const collectionFinish =
    'python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collect-finish --producer performance --producer-exit 0';
  const collectionValidate =
    'python3 scripts/release/native_coverage_result_cli.py --repo "{{REPO_ROOT}}" local-collection-validate --producer performance';
  const finishIndex = performanceCommands.indexOf(collectionFinish);
  const reportIndices = performanceReports.map((command) => performanceCommands.indexOf(command));
  if (
    performanceCommands.filter((command) => command === collectionFinish).length !== 1 ||
    performanceCommands.filter((command) => command === collectionValidate).length !== 1 ||
    finishIndex < Math.max(-1, ...reportIndices) ||
    performanceCommands[finishIndex + 1] !== collectionValidate
  )
    errors.push("performance collection authentication differs");
}

export function moonCoverageGraphVerified(
  policy: NonNullable<ContractPolicy["moon"]>,
  tasks: Map<string, MoonTask>,
  recipes: Map<string, string>,
  justfile: string,
  errors: string[],
): void {
  if (!policy.requiredHeavy.includes("unit-test") || !policy.requiredHeavy.includes("coverage"))
    return;
  moonCoverageRecipesVerified(recipes, justfile, errors);
  const aggregate = (recipes.get("coverage-result-check") ?? "").trim();
  if (
    aggregate !==
    'python3 scripts/release/native_coverage_local_aggregate.py --repo "{{REPO_ROOT}}"'
  )
    errors.push("moon coverage aggregate validation differs");
  if (tasks.get("coverage")?.deps.join("\0") !== "unit-test")
    errors.push("moon coverage aggregation must follow root coverage directly");
  if (tasks.get("unit-test")?.deps.join("\0") !== "performance-coverage")
    errors.push("moon root coverage must follow performance collection");
  if (moonClosure("performance-coverage", tasks).has("unit-test"))
    errors.push("moon performance collection runs after root coverage");
  if (!moonClosure("coverage", tasks).has("performance-coverage"))
    errors.push("moon coverage performance dependency missing");
  if (!moonClosure("unit-test", tasks).has("runtime-asset-script-test"))
    errors.push("moon root coverage prerequisites missing");
  moonAutomationContractGraphVerified(tasks, recipes, errors);
  moonRuntimeUnusedGraphVerified(tasks, recipes, errors);
  const assetAggregate = tasks.get("runtime-asset-script-test");
  if (
    assetAggregate === undefined ||
    assetAggregate.leaf !== "runtime-asset-script-aggregate-run" ||
    assetAggregate.deps.join("\0") !==
      ["runtime-asset-script-other", "runtime-unused-script-regression"].join("\0")
  )
    errors.push("moon asset script aggregate differs");
}
