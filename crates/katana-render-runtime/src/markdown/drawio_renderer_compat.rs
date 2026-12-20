use super::color_preset::DiagramColorPreset;
use super::{DiagramBlock, DiagramKind, DiagramResult};
use katana_render_drawio::markdown::{
    DiagramBlock as DrawioBlock, DiagramKind as DrawioKind,
    drawio_renderer::DrawioRendererOps as Owner,
};
use std::path::{Path, PathBuf};

pub use super::runtime_assets::{DRAWIO_JS_CHECKSUM, DRAWIO_JS_VERSION};
pub use types::DrawioRendererOps;

pub mod types {
    pub struct DrawioRendererOps;
}

impl DrawioRendererOps {
    pub fn default_install_path() -> Option<PathBuf> {
        Owner::default_install_path()
    }

    pub fn resolve_drawio_js() -> Result<PathBuf, String> {
        Owner::resolve_drawio_js()
    }

    pub fn find_drawio_js() -> Result<Option<PathBuf>, String> {
        Owner::find_drawio_js()
    }

    pub fn render_drawio_with_runtime_path(
        block: &DiagramBlock,
        drawio_js: &Path,
        preset: &DiagramColorPreset,
    ) -> DiagramResult {
        let input = DrawioBlock {
            kind: match block.kind {
                DiagramKind::Mermaid => DrawioKind::Mermaid,
                DiagramKind::PlantUml => DrawioKind::PlantUml,
                DiagramKind::DrawIo => DrawioKind::DrawIo,
                DiagramKind::MathJax => DrawioKind::MathJax,
            },
            source: block.source.clone(),
        };
        Owner::render_drawio_with_runtime_path(&input, drawio_js, preset)
    }
}
