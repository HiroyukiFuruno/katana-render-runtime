use super::super::html_browser::HtmlBrowserViewport;
use super::super::html_document::HtmlDocument;
use super::layout::HtmlLayoutRenderer;
use super::layout_measurement_cache::FlowMeasurementCache;
use super::svg::strip_generated_background;
use std::{
    cell::RefCell,
    collections::{HashMap, HashSet},
    rc::Rc,
};

/// 静的HTMLを既存のネイティブレイアウトに渡す。V8や外部資源の取得は行わない。
/// 親SVGへの配置・クリップ・背景合成と、書体scopeの共有は呼び出し側が担う。
pub(crate) struct StaticHtmlFragmentRenderer;

impl StaticHtmlFragmentRenderer {
    pub(crate) fn render(source: &str, viewport: HtmlBrowserViewport) -> Result<String, String> {
        let document = HtmlDocument::parse(source);
        let projection = document.interactive_projection_with_styles_at_width_and_focus(
            &HashMap::new(),
            viewport.logical_width(),
            &HashSet::new(),
            &HashSet::new(),
            &HashSet::new(),
        );
        let layout =
            HtmlLayoutRenderer::render_with_clickable_nodes_and_cache_and_input_frame_sources(
                &projection.nodes,
                viewport,
                (0.0, 0.0),
                (&HashMap::new(), None),
                &HashSet::new(),
                &projection.input_author_frame_sources,
                Rc::new(RefCell::new(FlowMeasurementCache::default())),
            )?;
        strip_generated_background(&layout.svg, viewport)
    }
}

#[cfg(test)]
#[path = "static_fragment_tests.rs"]
mod tests;
