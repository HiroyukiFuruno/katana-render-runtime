use super::{DiagramCommand, RenderInputFactory};
use crate::commands::{DiagramAction, ThemeModeArg};
use crate::system::ProcessService;
use katana_render_runtime::DiagramKind;
use std::path::{Path, PathBuf};
use tempfile::TempDir;

pub(super) struct InputFixture {
    _directory: TempDir,
    pub(super) root: PathBuf,
    pub(super) input: PathBuf,
    pub(super) output: PathBuf,
}

impl InputFixture {
    pub(super) fn new(file_name: &str, source: &str) -> Result<Self, Box<dyn std::error::Error>> {
        let directory = TempDir::new()?;
        let root = directory.path().canonicalize()?;
        let input = root.join(file_name);
        let output = root.join("output.svg");
        std::fs::write(&input, source)?;
        Ok(Self {
            _directory: directory,
            root,
            input,
            output,
        })
    }
}

#[test]
fn render_input_factory_sets_kind_and_source() {
    let input = RenderInputFactory::create(
        DiagramKind::Mermaid,
        "graph TD; A".to_string(),
        serde_json::Value::Null,
    );
    assert_eq!(input.kind, DiagramKind::Mermaid);
    assert_eq!(input.source, "graph TD; A");
}

#[test]
fn plantuml_theme_options_become_vendor_config() -> Result<(), Box<dyn std::error::Error>> {
    let config = RenderInputFactory::vendor_config(
        DiagramKind::PlantUml,
        Some("cyborg".to_string()),
        Some("/path/to/themes".to_string()),
        Some(ThemeModeArg::Light),
        Some("/tmp/krr-cache".into()),
    )?;

    assert_eq!(config["plantuml_theme"], "cyborg");
    assert_eq!(config["plantuml_theme_from"], "/path/to/themes");
    assert_eq!(config["plantuml_theme_mode"], "light");
    assert_eq!(config["plantuml_cache_dir"], "/tmp/krr-cache");
    Ok(())
}

#[test]
fn plantuml_theme_options_without_cache_dir_use_empty_cache_config()
-> Result<(), Box<dyn std::error::Error>> {
    let config = RenderInputFactory::vendor_config(
        DiagramKind::PlantUml,
        Some("cyborg".to_string()),
        None,
        Some(ThemeModeArg::Dark),
        None,
    )?;

    assert_eq!(config["plantuml_theme"], "cyborg");
    assert_eq!(config["plantuml_theme_from"], "");
    assert_eq!(config["plantuml_theme_mode"], "dark");
    assert_eq!(config["plantuml_cache_dir"], "");
    Ok(())
}

#[test]
fn non_plantuml_rejects_theme_options() {
    let result = RenderInputFactory::vendor_config(
        DiagramKind::Mermaid,
        Some("dark".to_string()),
        None,
        None,
        None,
    );

    assert!(result.is_err());
}

#[test]
fn runtime_option_validation_rejects_conflicting_plantuml_options() {
    let conflict = DiagramCommand::validate_runtime_options(
        DiagramKind::PlantUml,
        Some(&"runtime.jar".into()),
        Some(&"cache".into()),
    );
    let accepted = DiagramCommand::validate_runtime_options(DiagramKind::Mermaid, None, None);
    assert!(conflict.is_err());
    assert!(accepted.is_ok());
}

#[test]
fn plantuml_render_rejects_runtime_and_cache_conflict_before_reading_input() {
    let result = DiagramCommand::new(DiagramKind::PlantUml).run(DiagramAction::Render {
        source_options: crate::commands::DiagramSourceOptions::default(),
        input: "input-is-not-read.puml".into(),
        output: None,
        runtime: Some("runtime.jar".into()),
        theme: None,
        theme_from: None,
        theme_mode: None,
        cache_dir: Some("cache".into()),
    });

    assert!(
        matches!(result, Err(error) if error.to_string().contains("--runtime and --cache-dir"))
    );
}

#[test]
fn render_rejects_theme_options_for_non_plantuml_after_reading_input()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = InputFixture::new("input.mmd", "graph TD; A --> B")?;
    let result = DiagramCommand::new(DiagramKind::Mermaid).run(DiagramAction::Render {
        source_options: crate::commands::DiagramSourceOptions::default(),
        input: fixture.input.clone(),
        output: None,
        runtime: Some("runtime.js".into()),
        theme: Some("not-supported".to_string()),
        theme_from: Some("/themes".into()),
        theme_mode: None,
        cache_dir: None,
    });

    assert!(
        matches!(result, Err(error) if error.to_string().contains("currently supported only for plantuml"))
    );
    Ok(())
}

#[test]
fn vendor_config_is_null_without_plantuml_options() -> Result<(), Box<dyn std::error::Error>> {
    let config = RenderInputFactory::vendor_config(DiagramKind::Mermaid, None, None, None, None)?;

    assert!(config.is_null());
    Ok(())
}

#[test]
fn plantuml_render_reaches_config_validation_after_input_loading()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = InputFixture::new("input.puml", "@startuml\nAlice -> Bob\n@enduml")?;
    let result = DiagramCommand::new(DiagramKind::PlantUml).run(DiagramAction::Render {
        source_options: crate::commands::DiagramSourceOptions::default(),
        input: fixture.input.clone(),
        output: None,
        runtime: Some(fixture.root.join("missing-plantuml.jar")),
        theme: Some("bad theme".to_string()),
        theme_from: None,
        theme_mode: None,
        cache_dir: None,
    });

    assert!(result.is_err());
    Ok(())
}

fn assert_missing_runtime_render(
    kind: DiagramKind,
    fixture: InputFixture,
    runtime_name: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let result = DiagramCommand::new(kind).run(DiagramAction::Render {
        source_options: crate::commands::DiagramSourceOptions::default(),
        input: fixture.input.clone(),
        output: Some(fixture.output.clone()),
        runtime: Some(fixture.root.join(runtime_name)),
        theme: None,
        theme_from: None,
        theme_mode: None,
        cache_dir: None,
    });

    assert!(result.is_err());
    Ok(())
}

#[test]
fn mermaid_render_reports_missing_runtime() -> Result<(), Box<dyn std::error::Error>> {
    let fixture = InputFixture::new("input.md", "```mermaid\ngraph TD; A-->B\n```\n")?;
    assert_missing_runtime_render(
        DiagramKind::Mermaid,
        fixture,
        "missing-krr-mermaid-runtime.js",
    )
}

#[test]
fn drawio_render_reports_missing_runtime() -> Result<(), Box<dyn std::error::Error>> {
    let fixture = InputFixture::new("input.drawio", "<mxGraphModel />")?;
    assert_missing_runtime_render(
        DiagramKind::Drawio,
        fixture,
        "missing-krr-drawio-runtime.js",
    )
}

#[test]
fn drawio_reference_update_dispatches_to_drawio_recipe() -> Result<(), Box<dyn std::error::Error>> {
    const CHILD_FIXTURES_ENV: &str = "KRR_DRAWIO_REFERENCE_UNIT_CHILD_FIXTURES";

    if let Some(fixtures) = std::env::var_os(CHILD_FIXTURES_ENV) {
        return run_drawio_reference_update_child(fixtures);
    }

    let (project, fixtures) = drawio_reference_update_project()?;
    run_drawio_reference_update_child_process(project.path(), &fixtures, CHILD_FIXTURES_ENV)?;
    assert_drawio_reference_update_marker(&fixtures)?;
    Ok(())
}

fn run_drawio_reference_update_child(
    fixtures: std::ffi::OsString,
) -> Result<(), Box<dyn std::error::Error>> {
    const MIN_SCORE: f32 = 99.0;
    let fixtures = PathBuf::from(fixtures);
    let result = DiagramCommand::new(DiagramKind::Drawio).run(DiagramAction::ReferenceUpdate {
        fixtures: fixtures.clone(),
    });
    assert!(
        result.is_ok(),
        "Draw.io reference update failed: {result:?}"
    );
    DiagramCommand::new(DiagramKind::Drawio).run(DiagramAction::Compare {
        fixtures: fixtures.clone(),
        min_score: MIN_SCORE,
    })?;
    DiagramCommand::new(DiagramKind::Drawio).run(DiagramAction::Bench { fixtures })?;
    Ok(())
}

fn drawio_reference_update_project() -> Result<(TempDir, PathBuf), Box<dyn std::error::Error>> {
    let project = tempfile::tempdir()?;
    let fixtures = project.path().join("fixtures");
    std::fs::create_dir(&fixtures)?;
    std::fs::write(
        fixtures.join("example.drawio"),
        "<mxGraphModel><root /></mxGraphModel>",
    )?;
    std::fs::write(
        project.path().join("Justfile"),
        concat!(
            "drawio-reference fixtures:\n    @echo drawio-reference > \"{{fixtures}}/invocation.log\"\n",
            "drawio-compare fixtures min_score:\n    @echo drawio-compare {{min_score}} >> \"{{fixtures}}/invocation.log\"\n",
            "drawio-bench fixtures:\n    @echo drawio-bench >> \"{{fixtures}}/invocation.log\"\n",
        ),
    )?;
    Ok((project, fixtures))
}

fn run_drawio_reference_update_child_process(
    project: &Path,
    fixtures: &Path,
    child_fixtures_env: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    let status = ProcessService::create_command(std::env::current_exe()?)
        .current_dir(project)
        .arg("drawio_reference_update_dispatches_to_drawio_recipe")
        .env(child_fixtures_env, fixtures)
        .status()?;
    assert!(status.success(), "child unit test failed: {status}");
    Ok(())
}

fn assert_drawio_reference_update_marker(
    fixtures: &Path,
) -> Result<(), Box<dyn std::error::Error>> {
    let marker = std::fs::read_to_string(fixtures.join("invocation.log"))?;
    assert_eq!(
        marker.lines().collect::<Vec<_>>(),
        ["drawio-reference", "drawio-compare 99", "drawio-bench"]
    );
    Ok(())
}

#[path = "diagram_cmd_attestation_tests.rs"]
mod attestation_tests;

#[path = "diagram_cmd_rasterize_tests.rs"]
mod rasterize_tests;
