use super::{assert_contains_all, recipe_body, workspace_root};

#[test]
fn quality_gate_requires_the_html_runtime_in_the_crate_package()
-> Result<(), Box<dyn std::error::Error>> {
    let justfile = super::read_justfile(workspace_root()?)?;
    let package_check = recipe_body(&justfile, "html-runtime-package-check")?;
    let rust_lane = recipe_body(&justfile, "check-rust")?;
    assert!(
        rust_lane.contains("just html-runtime-package-check"),
        "the Cargo lane must require the HTML runtime package gate"
    );
    assert!(rust_lane.contains("just plantuml-runtime-package-check"));
    assert_contains_all(
        package_check,
        &["python3 -B scripts/release/module_packages.py html"],
    );
    assert_owner_package_contents(workspace_root()?)
}

fn assert_owner_package_contents(root: &std::path::Path) -> Result<(), Box<dyn std::error::Error>> {
    let package_contract =
        std::fs::read_to_string(root.join("scripts/release/module_package_contract.py"))?;
    let package_entry = std::fs::read_to_string(root.join("scripts/release/module_packages.py"))?;
    assert_contains_all(
        &package_contract,
        &[
            "src/renderer/backends/html_runtime/dom_bootstrap.js",
            "assets/test-fixtures/font-probes/recursive-latin-crsv-normal.ttf",
            "assets/test-fixtures/font-probes/native-class-ja-probe.svg",
            "assets/test-fixtures/font-probes/licenses/Recursive-OFL-1.1.txt",
        ],
    );
    assert_contains_all(
        &package_entry,
        &[
            "from module_package_contract import",
            "verify_runtime",
            "verify_owner",
        ],
    );
    Ok(())
}

#[test]
fn html_release_flow_never_requires_an_external_browser() -> Result<(), Box<dyn std::error::Error>>
{
    let root = workspace_root()?;
    let justfile = super::read_justfile(root)?;
    let release_check = recipe_body(&justfile, "release-check")?;
    assert!(!release_check.contains("browser-install"));
    for workflow_path in [
        ".github/workflows/release-preflight.yml",
        ".github/workflows/release.yml",
    ] {
        let workflow = std::fs::read_to_string(root.join(workflow_path))?;
        for forbidden in external_browser_release_tokens() {
            assert!(
                !workflow.contains(forbidden),
                "HTML release flow must not use an external browser: {forbidden}"
            );
        }
    }
    Ok(())
}

const README_PATH: &str = "README.md";
const RELEASE_DOC_PATH: &str = "docs/release.md";

#[test]
fn html_platform_prerequisite_and_fallback_policy_is_contractually_documented()
-> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    let readme = std::fs::read_to_string(root.join(README_PATH))?;
    let release_notes = std::fs::read_to_string(root.join(RELEASE_DOC_PATH))?;

    assert!(
        readme.contains("Platform Prerequisites for HTML"),
        "README must document HTML platform prerequisites"
    );
    assert!(
        readme.contains("system font fallback only") && readme.contains("tofu"),
        "README must document system fallback and tofu risk"
    );
    assert!(
        release_notes.contains("HTML 系プレビュー前提条件")
            && release_notes.contains("release contract"),
        "Release docs must document HTML platform prerequisites as release contract"
    );
    assert!(
        release_notes.contains("system font fallback") && release_notes.contains("tofu"),
        "Release docs must document system font fallback and tofu behavior"
    );
    assert!(
        release_notes.contains("外部ブラウザや WebView を経由せず"),
        "Release docs must explicitly state no external browser/WebView dependency"
    );
    Ok(())
}

fn external_browser_release_tokens() -> [&'static str; 5] {
    [
        "KRR_CHROMIUM",
        "KRR_CHROME_BIN",
        "krr-html-chromium",
        "html_chromium_engine",
        "Enable Chromium user namespace sandbox",
    ]
}
