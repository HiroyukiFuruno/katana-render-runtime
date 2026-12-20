#[path = "mixed_renderer/env_override.rs"]
mod env_override;

use env_override::EnvOverride;
use katana_render_contract::{
    RenderConfig, RenderContext, RenderInput, RenderKind, RenderPolicy, Renderer,
};
use katana_render_mermaid::RuntimePathResolver as MermaidRuntimePathResolver;
use katana_render_plantuml::PlantUmlRenderer;
use katana_render_plantuml::RuntimePathResolver as PlantUmlRuntimePathResolver;
use katana_svg_engine::markdown::svg_rasterize::{RasterizedSvg, SvgRasterizeOps};

static ENV_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[test]
fn mixed_mermaid_svg_plantuml_jni_svg_keeps_the_svg_route_stable() -> Result<(), String> {
    let _guard = ENV_LOCK.lock().map_err(|error| error.to_string())?;
    let _krr_jvm = EnvOverride::unset("KRR_PLANTUML_JVM");
    let _kdr_jvm = EnvOverride::unset("KDR_PLANTUML_JVM");
    let before = rasterize_mermaid()?;
    let plantuml_svg = render_plantuml_svg()?;
    assert!(!plantuml_svg.is_empty() && plantuml_svg.contains("<svg"));
    let after = rasterize_mermaid()?;
    assert_eq!((before.width, before.height), (after.width, after.height));
    assert_eq!(before.rgba, after.rgba);
    Ok(())
}

fn rasterize_mermaid() -> Result<RasterizedSvg, String> {
    let svg = render_mermaid_svg()?;
    SvgRasterizeOps::rasterize_svg(&svg, 1.0).map_err(|error| error.to_string())
}

fn render_mermaid_svg() -> Result<String, String> {
    let (_, renderer) =
        MermaidRuntimePathResolver::resolve_renderer(RenderKind::Mermaid, None, None)
            .map_err(|error| error.to_string())?;
    let output = renderer
        .render(&input(
            RenderKind::Mermaid,
            "flowchart TD\n    A[Start] --> B[End]",
        ))
        .map_err(|error| error.to_string())?;
    output
        .svg
        .contains("<svg")
        .then_some(output.svg)
        .ok_or_else(|| "Mermaid flowchart SVG root is missing".to_string())
}

fn render_plantuml_svg() -> Result<String, String> {
    let jar_path = PlantUmlRuntimePathResolver::resolve(RenderKind::PlantUml, None)
        .map_err(|error| error.to_string())?;
    let renderer = PlantUmlRenderer::with_runtime_path(jar_path);
    let output = renderer
        .render(&input_with_theme(
            RenderKind::PlantUml,
            "@startuml\nAlice -> Bob\n@enduml",
        ))
        .map_err(|error| error.to_string())?;
    Ok(output.svg)
}

fn input(kind: RenderKind, source: &str) -> RenderInput {
    RenderInput {
        kind,
        source: source.to_owned(),
        config: RenderConfig::default(),
        policy: RenderPolicy::default(),
        context: RenderContext::default(),
    }
}

fn input_with_theme(kind: RenderKind, source: &str) -> RenderInput {
    RenderInput {
        config: RenderConfig {
            vendor_config: serde_json::json!({
                "plantuml_theme": "cyborg",
                "plantuml_theme_mode": "light",
            }),
        },
        ..input(kind, source)
    }
}

#[test]
fn nested_override_restores_the_original_environment() -> Result<(), String> {
    let _guard = ENV_LOCK.lock().map_err(|error| error.to_string())?;
    let key = "KRR_TEST_MIXED_RENDERER_RESTORE";
    let original = std::env::var_os(key);
    {
        let _value = EnvOverride::set(key, "temporary");
        {
            let _empty = EnvOverride::unset(key);
            assert!(std::env::var_os(key).is_none());
        }
        assert_eq!(std::env::var_os(key), Some("temporary".into()));
    }
    assert_eq!(std::env::var_os(key), original);
    Ok(())
}
