use std::path::Path;
use std::process::Command;
#[path = "release/automation.rs"]
mod automation;
#[path = "release/coverage.rs"]
mod coverage;
#[path = "release/dependency_updates.rs"]
mod dependency_updates;
#[path = "release/html_distribution.rs"]
mod html_distribution;
#[path = "release/html_runtime.rs"]
mod html_runtime;
#[path = "release/publication.rs"]
mod publication;
#[path = "release/push_review.rs"]
mod push_review;
#[path = "release/release_history.rs"]
mod release_history;
#[path = "release/renderer_ownership.rs"]
mod renderer_ownership;
#[path = "release/snapshot_checker.rs"]
mod snapshot_checker;

fn workspace_root() -> Result<&'static Path, Box<dyn std::error::Error>> {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .ancestors()
        .nth(2)
        .ok_or_else(|| "workspace root is unavailable".into())
}

fn read_justfile(root: &Path) -> Result<String, Box<dyn std::error::Error>> {
    let output = Command::new("python3")
        .args(["-B", "scripts/release/just_source.py"])
        .current_dir(root)
        .output()?;
    if !output.status.success() {
        return Err(format!("just_source.py failed: {}", output.status).into());
    }
    Ok(String::from_utf8(output.stdout)?)
}

fn recipe_body<'a>(justfile: &'a str, recipe: &str) -> Result<&'a str, Box<dyn std::error::Error>> {
    let mut start = None;
    let mut offset = 0;
    for line in justfile.split_inclusive('\n') {
        let header = line.trim_end_matches(['\r', '\n']);
        let Some((name, _)) = header.split_once(':') else {
            offset += line.len();
            continue;
        };
        let name = name.trim();
        let is_recipe = name == recipe
            || name
                .strip_prefix(recipe)
                .is_some_and(|parameters| parameters.starts_with(char::is_whitespace));
        if is_recipe {
            start = Some((offset, name.len()));
            break;
        }
        offset += line.len();
    }
    let (start, header_len) = start.ok_or_else(|| format!("{recipe} recipe is missing"))?;
    let body = &justfile[start + header_len + 1..];
    Ok(body.split("\n\n").next().unwrap_or(body))
}

fn assert_contains_all(source: &str, required: &[&str]) {
    for fragment in required {
        assert!(
            source.contains(fragment),
            "missing required fragment: {fragment}"
        );
    }
}

fn assert_contains_none(source: &str, forbidden: &[&str]) {
    for fragment in forbidden {
        assert!(
            !source.contains(fragment),
            "unexpected fragment: {fragment}"
        );
    }
}

fn assert_moon_quality_dag(moon: &str, scheduler: &str, moon_workspace: &str) {
    assert!(scheduler.contains("\"krr:coverage\""));
    assert!(moon_workspace.contains("krr: '.'"));
    assert_contains_all(
        moon,
        &[
            "  performance-coverage:\n    command: ['just', 'performance-harness-coverage']\n    deps: ['heavy-native', 'check']",
            "  coverage:\n    command: ['just', 'coverage-result-check']\n    deps: ['unit-test']",
            "  unit-test:\n    command: ['just', 'root-test-and-coverage']\n    deps: ['performance-coverage']",
            "  check:\n    command: noop\n    inputs: *quality-inputs\n    deps:\n      - heavy-native\n      - runtime-asset-script-test\n      - automation-contract-test\n      - build-capacity-check",
            "  automation-performance-bootstrap-test:\n    command: ['just', 'automation-performance-bootstrap-test']\n    deps: ['static', 'runtime-asset-script-preflight']",
        ],
    );
    assert!(moon.contains(
        "  automation-contract-test:\n    command: noop\n    deps:\n      - automation-hooks-test\n      - automation-performance-bootstrap-test\n      - automation-quality-test\n      - automation-mermaid-test\n      - automation-validation-timing-test"
    ));
    for task in [
        "automation-hooks-test",
        "automation-quality-test",
        "automation-mermaid-test",
        "automation-validation-timing-test",
        "build-capacity-check",
    ] {
        assert!(moon.contains(&format!(
            "  {task}:\n    command: ['just', '{task}']\n    deps: ['static']"
        )));
    }
}
