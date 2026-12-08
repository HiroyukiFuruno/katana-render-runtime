type RowBounds = Vec<(f32, f32, f32)>;
type TextExtents = Vec<(f32, f32)>;
type ExactTextExtents<const N: usize> = [(f32, f32); N];

const VIEWPORT_WIDTH: u32 = 240;
const VIEWPORT_HEIGHT: u32 = 120;
const ROW_Y_EPSILON: f32 = 0.01;

use super::StaticHtmlFragmentRenderer;
use crate::markdown::svg_rasterize::SvgRasterizeOps;
use crate::renderer::backends::HtmlBrowserViewport;

fn viewport() -> Result<HtmlBrowserViewport, String> {
    HtmlBrowserViewport::new(VIEWPORT_WIDTH, VIEWPORT_HEIGHT, 1.0)
        .map_err(|error| error.to_string())
}

fn render(source: &str) -> Result<String, String> {
    SvgRasterizeOps::with_html_font_render_scope(|| {
        #[cfg(windows)]
        SvgRasterizeOps::enable_windows_font_snapshots();
        StaticHtmlFragmentRenderer::render(source, viewport()?)
    })
}

fn required_f32(
    node: roxmltree::Node<'_, '_>,
    attribute: &str,
    missing: &'static str,
) -> Result<f32, Box<dyn std::error::Error>> {
    Ok(node.attribute(attribute).ok_or(missing)?.parse()?)
}

fn baseline_pair(document: &roxmltree::Document<'_>) -> Result<[f32; 2], String> {
    let values = ["first", "second"].map(|text| {
        document
            .descendants()
            .find(|node| node.has_tag_name("text") && node.text() == Some(text))
            .and_then(|node| node.attribute("y"))
            .and_then(|value| value.parse::<f32>().ok())
    });
    match values {
        [Some(first), Some(second)] => Ok([first, second]),
        _ => Err("missing text baselines".to_string()),
    }
}

#[path = "static_fragment_metrics_tests.rs"]
mod metrics_tests;
#[path = "static_fragment_render_tests.rs"]
mod render_tests;
