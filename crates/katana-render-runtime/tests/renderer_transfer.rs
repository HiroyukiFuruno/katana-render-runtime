use katana_render_runtime::{
    DiagramKind, DrawioRenderer, MermaidRenderer, RenderConfig, RenderContext, RenderDiagnostics,
    RenderError, RenderInput, RenderOutput, RenderPolicy, Renderer, RendererProfile,
    RuntimeVersion,
};
use std::path::PathBuf;

#[path = "html_facade.rs"]
mod html_facade;

#[test]
fn svg_facade_exposes_preprocessor_and_returns_public_parse_error() {
    use katana_render_runtime::markdown::svg_rasterize::{SvgRasterizeError, SvgRasterizeOps};

    let svg = r#"<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20"><rect style="filter:drop-shadow(0 1px rgba(0,0,0,.5))"></svg>"#;
    // 前処理の出力はSVG側で検査し、ここでは公開シグネチャとエラー型を確認する。
    let _: fn(&str) -> String = SvgRasterizeOps::preprocess_for_rasterizer;
    assert!(matches!(
        SvgRasterizeOps::rasterize_svg(svg, 1.0),
        Err(SvgRasterizeError::ParseFailed(_))
    ));
}

#[test]
fn mermaid_renderer_reports_missing_runtime_without_stub_svg()
-> Result<(), Box<dyn std::error::Error>> {
    let renderer = MermaidRenderer::with_runtime_path(PathBuf::from(
        "target/kdr-tests/missing-mermaid.min.js",
    ));
    let input = RenderInput {
        kind: DiagramKind::Mermaid,
        source: "graph TD; A-->B".to_string(),
        config: RenderConfig::default(),
        policy: RenderPolicy::default(),
        context: RenderContext::default(),
    };

    let error = match renderer.render(&input) {
        Ok(_) => return Err("missing Mermaid runtime returned rendered output".into()),
        Err(error) => error,
    };

    assert!(matches!(error, RenderError::NotInstalled { .. }));
    Ok(())
}

#[test]
fn renderer_rejects_mismatched_diagram_kind_without_fallback()
-> Result<(), Box<dyn std::error::Error>> {
    let renderer = MermaidRenderer::with_runtime_path(PathBuf::from(
        "target/kdr-tests/missing-mermaid.min.js",
    ));
    let input = RenderInput {
        kind: DiagramKind::Drawio,
        source: "<mxGraphModel><root /></mxGraphModel>".to_string(),
        config: RenderConfig::default(),
        policy: RenderPolicy::default(),
        context: RenderContext::default(),
    };

    let error = match renderer.render(&input) {
        Ok(_) => return Err("mismatched diagram kind returned rendered output".into()),
        Err(error) => error,
    };

    assert!(matches!(error, RenderError::UnsupportedKind));
    Ok(())
}

#[test]
fn render_input_keeps_katana_adapter_relevant_fields() -> Result<(), Box<dyn std::error::Error>> {
    let input = RenderInput {
        kind: DiagramKind::Mermaid,
        source: "graph TD; A-->B".to_string(),
        config: RenderConfig {
            vendor_config: serde_json::json!({ "theme": "dark" }),
        },
        policy: RenderPolicy {
            max_width: Some(1200),
            max_height: Some(800),
            padding: Some(8),
            background: Some("#ffffff".to_string()),
            cache_profile: Some("katana-preview".to_string()),
        },
        context: RenderContext {
            theme_fingerprint: Some("theme-v1".to_string()),
            document_id: Some("workspace-file".to_string()),
            theme: None,
        },
    };

    let json = serde_json::to_value(&input)?;

    assert_eq!(json["kind"], "Mermaid");
    assert_eq!(json["source"], "graph TD; A-->B");
    assert_eq!(json["config"]["vendor_config"]["theme"], "dark");
    assert_eq!(json["policy"]["max_width"], 1200);
    assert_eq!(json["context"]["document_id"], "workspace-file");
    Ok(())
}

#[test]
fn render_output_exposes_adapter_relevant_metadata() {
    let output = RenderOutput {
        svg: "<svg width=\"20\" height=\"10\"></svg>".to_string(),
        width: 20.0,
        height: 10.0,
        view_box: "0 0 20 10".to_string(),
        runtime: RuntimeVersion {
            name: "mermaid".to_string(),
            version: "3.3.1".to_string(),
            checksum: Some(
                "217b66ef4279c33c141b4afe22effad10a91c02558dc70917be2c0981e78ed87".to_string(),
            ),
        },
        profile: RendererProfile {
            id: "mermaid-js".to_string(),
            description: Some("official runtime".to_string()),
        },
        diagnostics: RenderDiagnostics {
            warnings: Vec::new(),
            errors: Vec::new(),
        },
        cache_fingerprint: "fingerprint".to_string(),
    };

    assert!(output.svg.contains("<svg"));
    assert_eq!(output.width, 20.0);
    assert_eq!(output.height, 10.0);
    assert_eq!(output.runtime.name, "mermaid");
    assert!(output.runtime.checksum.is_some());
    assert_eq!(output.profile.id, "mermaid-js");
    assert_eq!(output.cache_fingerprint, "fingerprint");
}

#[test]
fn drawio_renderer_reports_missing_runtime_without_stub_svg()
-> Result<(), Box<dyn std::error::Error>> {
    let renderer =
        DrawioRenderer::with_runtime_path(PathBuf::from("target/kdr-tests/missing-drawio.min.js"));
    let input = RenderInput {
        kind: DiagramKind::Drawio,
        source: "<mxGraphModel><root /></mxGraphModel>".to_string(),
        config: RenderConfig::default(),
        policy: RenderPolicy::default(),
        context: RenderContext::default(),
    };

    let error = match renderer.render(&input) {
        Ok(_) => return Err("missing Draw.io runtime returned rendered output".into()),
        Err(error) => error,
    };

    assert!(matches!(error, RenderError::NotInstalled { .. }));
    Ok(())
}
