use super::super::html_browser::HtmlBrowserViewport;
use super::style::CssStyle;

const HALF_PAINT_PIXEL: f32 = 0.5;
const GENERATED_BACKGROUND: &str = r##"<rect width="100%" height="100%" fill="#ffffff"/>"##;

#[path = "svg_shadow.rs"]
mod shadow;

#[path = "svg_border.rs"]
mod border;
#[path = "svg_gradient.rs"]
mod gradient;

#[cfg(test)]
use gradient::LinearGradient;

#[cfg(test)]
#[path = "svg_tests.rs"]
mod tests;

pub(super) fn svg_header(viewport: HtmlBrowserViewport) -> String {
    format!("{}{GENERATED_BACKGROUND}", svg_root(viewport))
}

fn svg_root(viewport: HtmlBrowserViewport) -> String {
    let logical_width = viewport.logical_width();
    let logical_height = viewport.logical_height();
    format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" xml:space="preserve" width="{}" height="{}" viewBox="0 0 {logical_width} {logical_height}">"##,
        viewport.width, viewport.height
    )
}

/// Removes only the background emitted by `svg_header`; authored HTML paint is untouched.
pub(super) fn strip_generated_background(
    svg: &str,
    viewport: HtmlBrowserViewport,
) -> Result<String, String> {
    let header = svg_header(viewport);
    let root = svg_root(viewport);
    let content = svg
        .strip_prefix(&header)
        .ok_or_else(|| "static HTML layout SVG header differs".to_string())?;
    Ok(format!("{root}{content}"))
}

pub(super) fn box_svg(
    gradient_id: u64,
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    style: &CssStyle,
) -> String {
    if !width.is_finite() || !height.is_finite() || width <= 0.0 || height <= 0.0 {
        return String::new();
    }
    let (x, y, width, height) = snapped_box_geometry(x, y, width, height);
    let mut svg = String::new();
    shadow::append_shadow(&mut svg, gradient_id, (x, y, width, height), style);
    gradient::append_background(&mut svg, gradient_id, x, y, width, height, style);
    border::append_border(&mut svg, x, y, width, height, style);
    svg
}

pub(super) fn background_is_paintable(background: &str) -> bool {
    gradient::background_is_paintable(background)
}

/* WHY: Chrome は CSS box の両端を画素境界へ合わせて塗り、layout の小数座標は保持する。 */
fn snapped_box_geometry(x: f32, y: f32, width: f32, height: f32) -> (f32, f32, f32, f32) {
    let left = snap_paint_coordinate(x);
    let top = snap_paint_coordinate(y);
    let right = snap_paint_coordinate(x + width);
    let bottom = snap_paint_coordinate(y + height);
    (left, top, right - left, bottom - top)
}

pub(super) fn snap_paint_coordinate(value: f32) -> f32 {
    (value + HALF_PAINT_PIXEL).floor()
}

pub(super) fn escape_xml(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}
