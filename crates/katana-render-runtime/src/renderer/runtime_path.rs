use katana_render_contract::{DiagramKind, RenderError, Renderer};
use katana_render_plantuml::PlantUmlRenderer;
use std::path::PathBuf;

type RendererWithPath = (PathBuf, Box<dyn Renderer>);

pub struct RuntimePathResolver;

impl RuntimePathResolver {
    pub fn resolve_renderer(
        kind: DiagramKind,
        runtime_path: Option<PathBuf>,
        plantuml_cache_dir: Option<PathBuf>,
    ) -> Result<RendererWithPath, RenderError> {
        let resolve = match kind {
            DiagramKind::Mermaid => katana_render_mermaid::RuntimePathResolver::resolve_renderer,
            DiagramKind::Drawio => katana_render_drawio::RuntimePathResolver::resolve_renderer,
            DiagramKind::MathJax => katana_render_mathjax::RuntimePathResolver::resolve_renderer,
            DiagramKind::PlantUml => return Self::plantuml(runtime_path, plantuml_cache_dir),
        };
        resolve(kind, runtime_path, plantuml_cache_dir)
    }

    fn plantuml(
        runtime_path: Option<PathBuf>,
        cache: Option<PathBuf>,
    ) -> Result<RendererWithPath, RenderError> {
        let path =
            Self::resolve_with_plantuml_cache_dir(DiagramKind::PlantUml, runtime_path, cache)?;
        Ok((
            path.clone(),
            Box::new(PlantUmlRenderer::with_runtime_path(path)),
        ))
    }

    pub fn resolve(
        kind: DiagramKind,
        runtime_path: Option<PathBuf>,
    ) -> Result<PathBuf, RenderError> {
        Self::resolve_with_plantuml_cache_dir(kind, runtime_path, None)
    }

    pub fn resolve_with_plantuml_cache_dir(
        kind: DiagramKind,
        runtime_path: Option<PathBuf>,
        plantuml_cache_dir: Option<PathBuf>,
    ) -> Result<PathBuf, RenderError> {
        if let Some(path) = runtime_path {
            return Ok(path);
        }
        match kind {
            DiagramKind::Mermaid => katana_render_mermaid::RuntimePathResolver::resolve(kind, None),
            DiagramKind::Drawio => katana_render_drawio::RuntimePathResolver::resolve(kind, None),
            DiagramKind::MathJax => katana_render_mathjax::RuntimePathResolver::resolve(kind, None),
            DiagramKind::PlantUml => {
                katana_render_plantuml::RuntimePathResolver::resolve_with_plantuml_cache_dir(
                    kind,
                    None,
                    plantuml_cache_dir,
                )
            }
        }
    }
}

#[cfg(test)]
#[path = "runtime_path_tests.rs"]
mod tests;
