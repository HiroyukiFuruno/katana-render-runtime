use katana_ast_lint::KatanaAstLint;
use katana_ast_lint::config::KalConfig;
use kdr_linter::{KdrLinter, ViolationReport};
use std::path::{Path, PathBuf};

use crate::support as fixture_files;

use fixture_files::TestResult;

#[path = "violation_sources.rs"]
mod sources;

use sources::{bad_lib_source, cli_duplicate_source, long_type_only_source};

#[test]
fn reports_kal_shared_rule_families() -> TestResult<()> {
    let root = violation_workspace("rules")?;
    write_file(
        &root,
        "crates/katana-render-runtime/src/long_type_only.rs",
        &long_type_only_source(),
    )?;

    let report = kal_report(&root);
    for message in required_kal_messages() {
        assert!(report.contains(message), "{report}");
    }
    Ok(())
}

#[test]
fn reports_kdr_supplemental_rule_families() -> TestResult<()> {
    let root = violation_workspace("supplemental-rules")?;
    write_file(
        &root,
        "crates/katana-render-runtime/src/markdown/svg_rasterize_text_font_family.rs",
        "fn shared_font_selection() {}",
    )?;

    let violations = KdrLinter::lint_workspace(&root)?;
    assert_eq!(
        violations
            .iter()
            .filter(|violation| violation.rule == "font-platform-boundary")
            .count(),
        1,
    );
    let report = ViolationReport::format(&violations);
    for rule in required_supplemental_rules() {
        assert!(report.contains(rule), "{report}");
    }
    Ok(())
}

fn violation_workspace(name: &str) -> TestResult<PathBuf> {
    let root = temp_root(name);
    write_manifests(&root)?;
    write_file(
        &root,
        "crates/katana-render-runtime/src/bad.rs",
        &bad_lib_source(),
    )?;
    write_file(
        &root,
        "crates/katana-render-runtime-cli/src/bad.rs",
        cli_duplicate_source(),
    )?;
    Ok(root)
}

fn required_kal_messages() -> [&'static str; 7] {
    [
        "File exceeds 200-line limit",
        "Magic number",
        "Do not nest success paths with `if let Ok(...)`",
        "Public free function `exposed` detected",
        "Mixed logic and data",
        "ProcessService::create_command",
        "Standard `//` comments are prohibited",
    ]
}

fn required_supplemental_rules() -> [&'static str; 8] {
    [
        "function-length",
        "prohibited-method",
        "prohibited-type",
        "lazy-code",
        "prohibited-attribute",
        "renderer-boundary",
        "cli-renderer-duplication",
        "runtime-bundle-boundary",
    ]
}

fn kal_report(root: &Path) -> String {
    let mut config = kal_config();
    config.source_roots = vec![
        root.join("crates/katana-render-runtime/src"),
        root.join("crates/katana-render-runtime-cli/src"),
    ];
    let violations = KatanaAstLint::with_config(config).violations();
    violations
        .iter()
        .map(|it| {
            format!(
                "{}:{}:{} {}\n",
                it.file.display(),
                it.line,
                it.column,
                it.message
            )
        })
        .collect()
}

fn kal_config() -> KalConfig {
    KalConfig::default()
}

fn write_manifests(root: &Path) -> TestResult<()> {
    write_file(
        root,
        "crates/katana-render-runtime/Cargo.toml",
        lib_manifest(),
    )?;
    write_file(
        root,
        "crates/katana-render-runtime-cli/Cargo.toml",
        cli_manifest_missing_lib(),
    )
}

fn lib_manifest() -> &'static str {
    r#"
[package]
name = "katana-render-runtime"
version = "0.1.0"
edition = "2024"

[dependencies]
egui = "0.1"
cli_alias = { package = "katana-render-runtime-cli", version = "0.1" }
"#
}

fn cli_manifest_missing_lib() -> &'static str {
    r#"
[package]
name = "katana-render-runtime-cli"
version = "0.1.0"
edition = "2024"

[dependencies]
clap = "4"
"#
}

fn write_file(root: &Path, relative: &str, content: &str) -> TestResult<()> {
    fixture_files::write_file(root, relative, content).map(|_| ())
}

fn temp_root(name: &str) -> PathBuf {
    fixture_files::temp_root("kdr-linter", name)
}
