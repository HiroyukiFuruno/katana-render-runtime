mod runtime_path;

pub use katana_render_contract::{
    DiagramKind, RenderConfig, RenderContext, RenderDiagnostics, RenderError, RenderInput,
    RenderKind, RenderOutput, RenderPolicy, RenderThemeMode, RenderThemeSnapshot, Renderer,
    RendererProfile, RuntimeVersion,
};
pub use katana_render_drawio::DrawioRenderer;
pub use katana_render_html::{
    HTML_BROWSER_MAX_SOURCE_BYTES, HtmlArtifactError, HtmlArtifactProvenance, HtmlArtifactStore,
    HtmlBrowserError, HtmlBrowserFrame, HtmlBrowserInput, HtmlBrowserNavigation,
    HtmlBrowserNavigationEvent, HtmlBrowserOrigin, HtmlBrowserOverflowPolicy,
    HtmlBrowserPixelFormat, HtmlBrowserScrollMetrics, HtmlBrowserSession, HtmlBrowserSessionState,
    HtmlBrowserSource, HtmlBrowserViewport, HtmlFrameArtifact, HtmlRenderInput, HtmlRenderOutput,
    HtmlRenderer, HtmlRuntime, HtmlRuntimeError, HtmlRuntimeSession,
};
pub use katana_render_mathjax::MathJaxRenderer;
pub use katana_render_mermaid::MermaidRenderer;
pub use katana_render_plantuml::PlantUmlRenderer;
pub use runtime_path::RuntimePathResolver;

#[cfg(test)]
mod tests {
    use super::{DrawioRenderer, MathJaxRenderer, MermaidRenderer, PlantUmlRenderer};
    use crate::renderer::{
        DiagramKind, RenderConfig, RenderContext, RenderInput, RenderPolicy, Renderer,
    };

    #[test]
    fn renderers_reject_wrong_kind_before_runtime_execution() {
        let mermaid = MermaidRenderer::with_runtime_path("missing-mermaid.js".into());
        let drawio = DrawioRenderer::with_runtime_path("missing-drawio.js".into());
        let mathjax = MathJaxRenderer::with_runtime_path("missing-mathjax.js".into());
        let plantuml = PlantUmlRenderer::with_runtime_path("missing-plantuml.jar".into());

        assert!(mermaid.render(&input(DiagramKind::Drawio, "x")).is_err());
        assert!(drawio.render(&input(DiagramKind::Mermaid, "x")).is_err());
        assert!(mathjax.render(&input(DiagramKind::Mermaid, "x")).is_err());
        assert!(plantuml.render(&input(DiagramKind::Mermaid, "x")).is_err());
        assert!(mermaid.render(&input(DiagramKind::Mermaid, " ")).is_ok());
        assert!(drawio.render(&input(DiagramKind::Drawio, "x")).is_err());
        assert!(mathjax.render(&input(DiagramKind::MathJax, " ")).is_ok());
        assert!(plantuml.render(&input(DiagramKind::PlantUml, " ")).is_ok());
        assert!(plantuml.render(&input(DiagramKind::PlantUml, "x")).is_ok());
    }

    fn input(kind: DiagramKind, source: &str) -> RenderInput {
        RenderInput {
            kind,
            source: source.to_string(),
            config: RenderConfig::default(),
            policy: RenderPolicy::default(),
            context: RenderContext::default(),
        }
    }
}
