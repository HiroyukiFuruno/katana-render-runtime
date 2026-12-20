use super::RuntimePathResolver;
use crate::renderer::{
    DiagramKind, RenderConfig, RenderContext, RenderError, RenderInput, RenderPolicy,
};
use katana_render_plantuml::PLANTUML_JAR_VERSION;
use katana_render_support::process::ProcessService;
use std::path::PathBuf;

#[path = "runtime_path_owner_tests.rs"]
mod owner_tests;

#[test]
fn explicit_runtime_path_wins_at_surface_boundary() -> Result<(), Box<dyn std::error::Error>> {
    let path = PathBuf::from("/tmp/runtime.js");
    assert_eq!(
        RuntimePathResolver::resolve(DiagramKind::Mermaid, Some(path.clone()))?,
        path
    );
    Ok(())
}

#[test]
fn explicit_invalid_utf8_runtime_reports_bundle_read_failure()
-> Result<(), Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let path = directory.path().join("invalid.js");
    std::fs::write(&path, [0xff])?;
    for (kind, source, expected) in [
        (
            DiagramKind::Mermaid,
            "graph TD; A-->B",
            "Failed to read Mermaid.js bundle",
        ),
        (
            DiagramKind::Drawio,
            "<mxGraphModel/>",
            "Failed to read Draw.io JavaScript bundle",
        ),
    ] {
        let (_, renderer) = RuntimePathResolver::resolve_renderer(kind, Some(path.clone()), None)?;
        assert!(matches!(renderer.render(&renderer_input(kind, source)),
            Err(RenderError::Runtime(message)) if message.starts_with(expected)));
    }
    Ok(())
}

#[test]
fn plantuml_cache_dir_can_be_overridden_at_api_boundary() -> Result<(), Box<dyn std::error::Error>>
{
    let cache_dir = PathBuf::from("/tmp/krr-api-cache");
    let resolved = RuntimePathResolver::resolve_with_plantuml_cache_dir(
        DiagramKind::PlantUml,
        None,
        Some(cache_dir.clone()),
    )?;
    assert!(resolved.starts_with(cache_dir));
    assert!(resolved.to_string_lossy().contains(PLANTUML_JAR_VERSION));
    assert!(resolved.ends_with("plantuml.jar"));
    Ok(())
}

#[test]
fn plantuml_default_runtime_path_is_resolvable() -> Result<(), Box<dyn std::error::Error>> {
    let resolved = RuntimePathResolver::resolve(DiagramKind::PlantUml, None)?;
    assert!(resolved.to_string_lossy().contains(PLANTUML_JAR_VERSION));
    assert!(resolved.ends_with("plantuml.jar"));
    Ok(())
}

#[test]
fn plantuml_renderer_selects_default_and_requested_cache_paths()
-> Result<(), Box<dyn std::error::Error>> {
    let cache = tempfile::tempdir()?;
    let (default, _) = RuntimePathResolver::resolve_renderer(DiagramKind::PlantUml, None, None)?;
    let (selected, _) = RuntimePathResolver::resolve_renderer(
        DiagramKind::PlantUml,
        None,
        Some(cache.path().into()),
    )?;
    assert!(default.ends_with("plantuml.jar"));
    assert!(default.to_string_lossy().contains(PLANTUML_JAR_VERSION));
    assert!(selected.starts_with(cache.path()));
    assert!(selected.ends_with("plantuml.jar"));
    Ok(())
}

#[test]
fn javascript_runtime_overrides_select_existing_files() -> Result<(), Box<dyn std::error::Error>> {
    let temp = tempfile::tempdir()?;
    for (kind, variable) in javascript_override_cases() {
        let runtime = temp.path().join(format!("{variable}.js"));
        std::fs::write(&runtime, b"fixture runtime")?;
        let (resolved, _) =
            RuntimePathResolver::resolve_renderer(kind, Some(runtime.clone()), None)?;
        assert_eq!(resolved, runtime);
    }
    Ok(())
}

#[test]
fn javascript_without_override_selects_bundled_runtimes() -> Result<(), Box<dyn std::error::Error>>
{
    for (kind, _) in javascript_override_cases() {
        let resolved = RuntimePathResolver::resolve(kind, None)?;
        assert!(!resolved.as_os_str().is_empty());
        if kind == DiagramKind::MathJax {
            assert!(resolved.ends_with("generated/mathjax-runtime.min.js"));
        }
    }
    Ok(())
}

fn javascript_override_cases() -> impl Iterator<Item = (DiagramKind, &'static str)> {
    [
        (DiagramKind::Mermaid, "MERMAID_JS"),
        (DiagramKind::Drawio, "DRAWIO_JS"),
        (DiagramKind::MathJax, "MATHJAX_JS"),
    ]
    .into_iter()
}

fn renderer_input(kind: DiagramKind, source: &str) -> RenderInput {
    RenderInput {
        kind,
        source: source.to_owned(),
        config: RenderConfig::default(),
        policy: RenderPolicy::default(),
        context: RenderContext::default(),
    }
}
