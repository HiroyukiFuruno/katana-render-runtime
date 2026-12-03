use crate::renderer::backends::html_browser::HtmlBrowserViewport;
use crate::renderer::backends::html_interactive::layout::HtmlLayoutRenderer;
use crate::renderer::backends::html_interactive::style::CssStyle;
use crate::renderer::backends::html_interactive::text_metrics::text_width;
use std::collections::HashMap;

const VIEWPORT_WIDTH: u32 = 320;
const VIEWPORT_HEIGHT: u32 = 240;
const CENTER_X: f32 = 60.0;
const TOP_Y: f32 = 20.0;
const SCROLL_X: f32 = 2.0;
const SCROLL_Y: f32 = 5.0;

#[test]
fn upright_text_is_centered_and_scroll_adjusted() {
    let mut renderer = renderer();
    let style = CssStyle::browser_default();
    renderer.scroll_x = SCROLL_X;
    renderer.paint_vertical_text("日", CENTER_X, TOP_Y, &style, false);
    let expected_x = CENTER_X - SCROLL_X - text_width("日", &style) / 2.0;
    assert!(renderer.svg.contains(&format!("<text x=\"{expected_x}\"")));
    assert!(!renderer.svg.contains("rotate("));
    assert!(renderer.svg.contains("id=\"krr-html-text-1\""));
}

#[test]
fn sideways_text_rotates_whole_shaped_run_and_tracks_scroll() {
    let mut renderer = renderer();
    let style = CssStyle::browser_default();
    renderer.scroll_x = SCROLL_X;
    renderer.paint_vertical_text("AB", CENTER_X, TOP_Y, &style, true);
    assert!(renderer.svg.contains("<g transform=\"rotate(90 58 15)\">"));
    assert!(renderer.svg.contains("AB"));
    assert!(renderer.svg.contains("id=\"krr-html-text-1\""));
}

#[test]
fn empty_vertical_run_does_not_emit_a_text_node() {
    let mut renderer = renderer();
    let initial = renderer.svg.clone();
    renderer.paint_vertical_text("", CENTER_X, TOP_Y, &CssStyle::browser_default(), true);
    assert_eq!(renderer.svg, initial);
}

fn renderer() -> HtmlLayoutRenderer {
    let viewport = HtmlBrowserViewport {
        width: VIEWPORT_WIDTH,
        height: VIEWPORT_HEIGHT,
        device_scale_factor: 1.0,
    };
    HtmlLayoutRenderer::new(viewport, SCROLL_Y, &HashMap::new(), None)
}
