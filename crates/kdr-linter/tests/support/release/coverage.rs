use super::{assert_contains_all, assert_contains_none, recipe_body, workspace_root};
use std::path::Path;

#[test]
fn coverage_gate_remains_strict_and_includes_integration_targets()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let justfile = std::fs::read_to_string(root.join("Justfile"))?;
    let unit = recipe_body(&justfile, "unit-test")?;
    let coverage = recipe_body(&justfile, "coverage")?;
    let recipe = recipe_body(&justfile, "root-test-and-coverage")?;
    let aggregate = recipe_body(&justfile, "coverage-result-check")?;

    assert_unit_test_recipe(unit);
    assert_coverage_recipe_arms(coverage);
    assert_root_coverage_contract(root, &justfile, recipe)?;
    assert_coverage_aggregate_contract(aggregate);
    assert_coverage_defaults(&justfile);
    Ok(())
}

fn assert_unit_test_recipe(recipe: &str) {
    assert_eq!(
        recipe.trim(),
        "plantuml-install\n    CARGO_BUILD_JOBS={{quote(JOBS)}} {{CARGO}} nextest run --workspace --all-targets --all-features --locked --no-fail-fast --retries 0 --user-config-file \"{{REPO_ROOT}}/scripts/release/nextest-local-user.toml\"{{NEXTEST_THREAD_ARGS}}"
    );
}

fn assert_coverage_recipe_arms(coverage: &str) {
    assert_eq!(
        coverage
            .lines()
            .map(str::trim)
            .filter(|line| !line.is_empty())
            .collect::<Vec<_>>(),
        [
            "just performance-harness-coverage",
            "just root-test-and-coverage",
            "just coverage-result-check",
        ]
    );
}

fn assert_root_coverage_contract(
    root: &Path,
    justfile: &str,
    recipe: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let producer =
        std::fs::read_to_string(root.join("scripts/release/native_nextest_root_coverage.py"))?;
    let commands =
        std::fs::read_to_string(root.join("scripts/release/native_nextest_coverage_commands.py"))?;
    assert_root_coverage_recipe(justfile, recipe);
    assert_root_coverage_producer(&producer);
    assert_root_coverage_commands(&commands);
    assert_root_coverage_stage_order(&producer)?;
    assert_contains_none(
        &format!("{recipe}\n{producer}\n{commands}"),
        &[
            "--fail-under-lines",
            "--fail-uncovered-lines",
            "rm -rf target/",
            "cargo clean",
            "--ignore-run-fail",
        ],
    );
    Ok(())
}

fn assert_root_coverage_recipe(justfile: &str, recipe: &str) {
    assert!(
        justfile
            .lines()
            .any(|line| line == "root-test-and-coverage: plantuml-install")
    );
    assert_eq!(
        recipe.trim(),
        "plantuml-install\n    CARGO={{quote(CARGO)}} CARGO_BUILD_JOBS={{quote(JOBS)}} TEST_THREADS={{quote(TEST_THREADS)}} python3 scripts/release/native_nextest_root_coverage.py --repo \"{{REPO_ROOT}}\""
    );
}

fn assert_root_coverage_producer(producer: &str) {
    assert_contains_all(
        producer,
        &[
            "cargo = shlex.split(os.environ.get(\"CARGO\", \"cargo\"))",
            "os.environ.get(\"TEST_THREADS\", \"1\")",
            "clean_arguments()",
            "nextest_arguments(repo, threads, parent)",
            "report_arguments(repo)",
            "local.local_collect_finish(repo, \"root\", 0)",
        ],
    );
}

fn assert_root_coverage_commands(commands: &str) {
    assert_contains_all(
        commands,
        &[
            "\"llvm-cov\", \"clean\", \"--workspace\", \"--profraw-only\"",
            "\"llvm-cov\", \"nextest\", \"--workspace\", \"--all-targets\", \"--all-features\"",
            "\"--cargo-profile\", \"krr-coverage\", \"--no-report\"",
            "\"llvm-cov\", \"report\", \"--workspace\", \"--profile\", \"krr-coverage\"",
            "\"--show-missing-lines\", \"--ignore-filename-regex\", root_coverage_ignore_regex(repo)",
            "\"--output-path\", str(repo / REPORT_DIRECTORY / \"root.json\")",
        ],
    );
}

fn assert_root_coverage_stage_order(producer: &str) -> Result<(), Box<dyn std::error::Error>> {
    let mut remaining = producer
        .split("def run_root(repo: Path) -> int:")
        .nth(1)
        .ok_or("root coverage producer must define run_root")?;
    for stage in [
        "identity_sha, cacheable = _begin(repo)",
        "code, run_id = _test(repo, cargo, os.environ.get(\"TEST_THREADS\", \"1\"),",
        "report = _guarded(repo, \"--coverage-collection-domain\", cargo, report_arguments(repo))",
        "code = _execute(directory, \"report\", report, repo, _child_environment(repo))",
        "local.local_collect_finish(repo, \"root\", 0)",
    ] {
        let position = remaining
            .find(stage)
            .ok_or("missing ordered root coverage stage")?;
        remaining = &remaining[position + stage.len()..];
    }
    Ok(())
}

fn assert_coverage_aggregate_contract(recipe: &str) {
    assert_eq!(
        recipe
            .lines()
            .map(str::trim)
            .filter(|line| !line.is_empty())
            .collect::<Vec<_>>(),
        ["python3 scripts/release/native_coverage_local_aggregate.py --repo \"{{REPO_ROOT}}\""]
    );
}

fn assert_coverage_defaults(justfile: &str) {
    assert_contains_all(
        justfile,
        &[
            "COVERAGE_MIN_LINES := env_var_or_default(\"COVERAGE_MIN_LINES\", \"100\")",
            "COVERAGE_MAX_UNCOVERED_LINES := env_var_or_default(\"COVERAGE_MAX_UNCOVERED_LINES\", \"0\")",
        ],
    );
}
