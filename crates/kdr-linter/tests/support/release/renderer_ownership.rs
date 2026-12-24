use super::{read_justfile, recipe_body, workspace_root};
use std::path::Path;

// テスト目的だけでレンダラーの内部実装をKRRから直接扱わない。
fn implementation_dependency(manifest: &toml::Table) -> Option<&str> {
    let dependencies = manifest.get("dev-dependencies")?.as_table()?;
    dependencies.iter().find_map(|(alias, declaration)| {
        let name = declaration
            .get("package")
            .and_then(toml::Value::as_str)
            .unwrap_or(alias);
        matches!(name, "taffy" | "markup5ever" | "html5ever" | "roxmltree").then_some(name)
    })
}

fn owner_suite(path: &Path) -> bool {
    let Some(stem) = path.file_stem().and_then(|name| name.to_str()) else {
        return false;
    };
    stem.starts_with("drawio_katana_transfer")
        || matches!(
            stem,
            "drawio_official_transfer"
                | "mermaid_katana_transfer"
                | "mermaid_live_class_diagnostic"
                | "plantuml_renderer"
                | "mathjax_renderer"
                | "html_dom_coverage"
                | "html_public_consumer_tests"
                | "html_public_layout"
                | "html_table_vertical_alignment"
                | "taffy_position_bridge"
        )
}

#[test]
fn runtime_tests_leave_renderer_suites_with_their_owners() -> Result<(), Box<dyn std::error::Error>>
{
    let root = workspace_root()?.join("crates/katana-render-runtime");
    let manifest = std::fs::read_to_string(root.join("Cargo.toml"))?.parse::<toml::Table>()?;
    assert_eq!(implementation_dependency(&manifest), None);
    for entry in ignore::Walk::new(root.join("tests")) {
        let entry = entry?;
        let path = entry.path();
        if path.extension().is_some_and(|ext| ext == "rs") {
            assert!(
                !owner_suite(path),
                "renderer suite copied into KRR: {path:?}"
            );
        }
    }
    Ok(())
}

fn invokes_owner_scoring(recipe: &str) -> bool {
    recipe
        .lines()
        .filter(|line| !line.trim_start().starts_with('#'))
        .any(|line| {
            line.split(|ch: char| !ch.is_ascii_alphanumeric() && ch != '-' && ch != '_')
                .any(owner_command)
        })
}

fn owner_command(command: &str) -> bool {
    let Some((renderer, action)) = command.split_once('-') else {
        return false;
    };
    match renderer {
        "html" => {
            (action.contains("fidelity-") && action.contains("check"))
                || action.starts_with("performance-catalog-captures")
                || matches!(
                    action,
                    "interaction-check"
                        | "performance-evidence-produce"
                        | "performance-nonregression-check"
                )
        }
        "mermaid" | "drawio" | "plantuml" => matches!(
            action.split('-').next(),
            Some("compare" | "reference" | "score" | "bench")
        ),
        _ => false,
    }
}

#[test]
fn integration_entrypoints_do_not_rescore_individual_renderers()
-> Result<(), Box<dyn std::error::Error>> {
    let justfile = read_justfile(workspace_root()?)?;
    for name in [
        "check",
        "check-rust",
        "check-assets",
        "check-contracts",
        "depends-update-all",
        "depends-update-mutations",
        "release-quality",
        "release-specific",
        "release-check",
        "release-verify",
        "release-preflight-check",
    ] {
        let body = recipe_body(&justfile, name)?;
        assert!(!invokes_owner_scoring(body), "renderer scoring in {name}");
    }
    Ok(())
}

#[test]
fn ci_and_moon_leave_scoring_to_renderers() -> Result<(), Box<dyn std::error::Error>> {
    let root = workspace_root()?;
    for name in [
        "moon.yml",
        ".github/workflows/test-and-build.yml",
        ".github/workflows/release-preflight.yml",
    ] {
        let source = std::fs::read_to_string(root.join(name))?;
        assert!(
            !invokes_owner_scoring(&source),
            "renderer scoring in {name}"
        );
    }
    Ok(())
}

#[test]
fn detects_copied_suites_and_renamed_dependencies() -> Result<(), toml::de::Error> {
    let alias = "[dev-dependencies]\nlayout = { package = 'taffy', version = '1' }";
    assert_eq!(implementation_dependency(&alias.parse()?), Some("taffy"));
    assert!(owner_suite(Path::new(
        "nested/drawio_katana_transfer_render_tests.rs"
    )));
    assert!(owner_suite(Path::new("html_public_layout.rs")));
    assert!(!owner_suite(Path::new("html_facade.rs")));
    Ok(())
}

#[test]
fn distinguishes_owner_scoring_from_consumer_checks() {
    assert!(invokes_owner_scoring("just drawio-compare-full 99"));
    assert!(invokes_owner_scoring("just mermaid-reference-all"));
    assert!(invokes_owner_scoring("just plantuml-compare file.puml"));
    assert!(invokes_owner_scoring("just mermaid-score-strict"));
    assert!(invokes_owner_scoring(
        "just html-input-state-fidelity-check"
    ));
    assert!(invokes_owner_scoring("just html-release-fidelity-check"));
    assert!(invokes_owner_scoring(
        "just html-performance-evidence-produce"
    ));
    assert!(invokes_owner_scoring("deps: ['html-fidelity-check']"));
    assert!(!invokes_owner_scoring("just html-fidelity-probe-build"));
    assert!(!invokes_owner_scoring(
        "just html-performance-publication-check"
    ));
    assert!(!invokes_owner_scoring("just html-harness-contract-check"));
    assert!(!invokes_owner_scoring(
        "just html-diagram-consumer-check final tmp/report"
    ));
}
