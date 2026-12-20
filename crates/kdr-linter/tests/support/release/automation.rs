use super::{assert_contains_all, assert_moon_quality_dag, recipe_body, workspace_root};

#[test]
fn local_quality_gate_runs_repository_automation_contract_tests()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let justfile = std::fs::read_to_string(root.join("Justfile"))?;
    let check = recipe_body(&justfile, "check")?;
    let release_test_runner =
        std::fs::read_to_string(root.join("scripts/release/run_html_performance.py"))?;
    let scheduler = std::fs::read_to_string(root.join("scripts/hooks/run_parallel_checks.py"))?;
    let moon = std::fs::read_to_string(root.join("moon.yml"))?;
    let moon_workspace = std::fs::read_to_string(root.join(".moon/workspace.yml"))?;

    assert!(check.contains("run_parallel_checks.py"));
    assert_moon_quality_dag(&moon, &scheduler, &moon_workspace);
    assert_python_automation_discovery(&justfile, &release_test_runner)?;
    Ok(())
}

fn assert_python_automation_discovery(
    justfile: &str,
    release_test_runner: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(
        recipe_body(justfile, "automation-contract-test")?.trim(),
        "bun run moon exec krr:automation-contract-test",
        "automation contract entrypoint must dispatch through Moon"
    );
    for (recipe, command) in AUTOMATION_DISCOVERY_COMMANDS {
        assert_contains_all(recipe_body(justfile, recipe)?, &[command]);
    }
    assert!(
        release_test_runner.contains(
            "elif mode == \"test\":\n        return [sys.executable, \"-m\", \"unittest\", \"discover\", \"-s\", \"scripts/release\", \"-p\", \"*_test.py\", \"--failfast\", *arguments]"
        ),
        "release test runner must discover scripts/release *_test.py with failfast"
    );
    Ok(())
}

const AUTOMATION_DISCOVERY_COMMANDS: [(&str, &str); 5] = [
    (
        "automation-hooks-test",
        "unittest discover -s scripts/hooks -p '*_test.py' --failfast",
    ),
    (
        "automation-performance-bootstrap-test",
        "python3 scripts/release/run_html_performance.py --bootstrap test --reuse-release-tests",
    ),
    (
        "automation-quality-test",
        "unittest discover -s scripts/quality -p '*_test.py' --failfast",
    ),
    (
        "automation-mermaid-test",
        "unittest discover -s scripts/mermaid -p '*_test.py' --failfast",
    ),
    (
        "automation-validation-timing-test",
        "unittest discover -s scripts/validation-timing -p test_measure.py --failfast",
    ),
];
