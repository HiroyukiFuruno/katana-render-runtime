use super::{recipe_body, workspace_root};

#[test]
fn release_check_requires_all_quality_and_publish_readiness_gates()
-> Result<(), Box<dyn std::error::Error>> {
    let justfile = std::fs::read_to_string(workspace_root()?.join("Justfile"))?;
    let release_check = recipe_body(&justfile, "release-check")?;
    let quality = recipe_body(&justfile, "release-quality")?;
    let specific = recipe_body(&justfile, "release-specific")?;

    for required_gate in ["release-quality", "release-specific"] {
        assert!(
            release_check.contains(required_gate),
            "release-check must require {required_gate}"
        );
    }
    for required_gate in ["check", "html-performance-publication-check"] {
        assert!(
            quality.contains(required_gate),
            "release-quality must require {required_gate}"
        );
    }
    for required_gate in ["release-openspec-archive", "release-verify"] {
        assert!(
            specific.contains(required_gate),
            "release-specific must require {required_gate}"
        );
    }
    Ok(())
}

#[test]
fn release_verify_tests_the_packaged_library_sources() -> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let justfile = std::fs::read_to_string(root.join("Justfile"))?;
    let recipe = recipe_body(&justfile, "release-verify")?;
    let packaged_runtime_test =
        std::fs::read_to_string(root.join("scripts/release/test_packaged_runtime.py"))?;

    assert!(recipe.contains("python3 scripts/release/test_packaged_runtime.py"));
    for required_option in ["\"--lib\"", "\"--locked\"", "\"--offline\""] {
        assert!(
            packaged_runtime_test.contains(required_option),
            "packaged runtime test must retain {required_option}"
        );
    }
    Ok(())
}

#[test]
fn crates_publish_retries_transient_registry_failures_with_a_visibility_probe()
-> Result<(), Box<dyn std::error::Error>> {
    let script =
        std::fs::read_to_string(workspace_root()?.join("scripts/release/publish-crates.sh"))?;

    assert!(script.contains("PUBLISH_ATTEMPTS:-3"));
    assert!(script.contains("PUBLISH_RETRY_DELAY_SECONDS:-10"));
    assert!(script.contains("cargo info \"${package}@${version}\""));
    assert!(script.contains("if cargo publish"));
    assert!(script.contains("sleep \"${delay}\""));
    Ok(())
}

#[test]
fn publish_recovery_uses_the_immutable_release_tag_with_current_retry_tools()
-> Result<(), Box<dyn std::error::Error>> {
    let workflow = std::fs::read_to_string(
        workspace_root()?.join(".github/workflows/release-publish-retry.yml"),
    )?;

    assert!(workflow.contains("path: release-source"));
    assert!(workflow.contains("ref: ${{ inputs.version }}"));
    assert!(workflow.contains("git -C release-source rev-parse HEAD"));
    assert!(workflow.contains("../release-tools/scripts/release/publish-crates.sh"));
    Ok(())
}

#[test]
fn archive_gate_release_recipe_runs_the_script_contract_test()
-> Result<(), Box<dyn std::error::Error>> {
    let justfile = std::fs::read_to_string(workspace_root()?.join("Justfile"))?;
    let recipe = recipe_body(&justfile, "release-openspec-archive")?;

    assert!(recipe.contains("bash scripts/release/check-openspec-release-archive.sh --self-test"));
    assert!(
        recipe.contains("bash scripts/release/check-openspec-release-archive.sh \"{{VERSION}}\"")
    );
    Ok(())
}

#[test]
fn linux_release_workflows_install_the_runtime_test_prerequisites()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    for workflow_path in [
        ".github/workflows/release-preflight.yml",
        ".github/workflows/release.yml",
    ] {
        let workflow = std::fs::read_to_string(root.join(workflow_path))?;
        assert!(
            workflow.contains("run: bash scripts/release/install-linux-runtime-prerequisites.sh"),
            "{workflow_path} must install the Linux runtime test prerequisites"
        );
    }
    Ok(())
}

#[test]
fn release_workflow_runs_safe_cleanup_after_crates_publish()
-> Result<(), Box<dyn std::error::Error>> {
    let workflow =
        std::fs::read_to_string(workspace_root()?.join(".github/workflows/release.yml"))?;
    let publish = workflow
        .find("- name: Publish crates.io")
        .ok_or("crates.io publish step is missing")?;
    let cleanup = workflow
        .find("- name: Cleanup published release state")
        .ok_or("release cleanup step is missing")?;

    assert!(
        publish < cleanup,
        "cleanup must run after crates.io publish"
    );
    assert!(workflow.contains("python3 scripts/release/cleanup_release_state.py"));
    assert!(workflow.contains("--release-branch \"${RELEASE_BRANCH}\""));
    Ok(())
}
