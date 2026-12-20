pub use katana_render_mathjax::markdown::mathjax_renderer;
pub use katana_render_mermaid::markdown::{mermaid_renderer, types};
pub use katana_render_plantuml::markdown::plantuml_renderer;
pub use katana_render_support::color_preset;
pub use katana_svg_engine::markdown::svg_rasterize;

#[path = "drawio_renderer_compat.rs"]
pub mod drawio_renderer;
#[path = "runtime_assets_compat.rs"]
pub mod runtime_assets;

pub use types::{
    DiagramBlock, DiagramKind, DiagramResult, DiagramValidationError, KatanaRenderer,
    MarkdownError, MarkdownRenderOps, NoOpRenderer, RasterizeOps, RenderOptions,
};
