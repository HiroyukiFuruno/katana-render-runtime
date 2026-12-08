use super::{CssStyle, HtmlLayoutRenderer, text_baseline_offset, text_width};
use crate::markdown::svg_rasterize::SvgRasterizeOps;

#[cfg(test)]
#[path = "layout_paint_vertical_tests.rs"]
mod tests;

const VERTICAL_SIDEWAYS_ROTATION: u16 = 90;

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn paint_vertical_text(
        &mut self,
        text: &str,
        center_x: f32,
        top_y: f32,
        style: &CssStyle,
        sideways: bool,
    ) {
        if text.is_empty() {
            return;
        }
        let width = text_width(text, style);
        let center_x = center_x - self.scroll_x;
        let top_y = top_y - self.scroll_y;
        let baseline = top_y + text_baseline_offset(text, style);
        let (x, y) = vertical_text_origin(text, center_x, baseline, width, style, sideways);
        let markup = self.text_line_markup(text, x, y, style, width, None);
        let markup = self.generated_html_text_provenance.record(markup);
        if sideways {
            self.svg.push_str(&format!(
                "<g transform=\"rotate({VERTICAL_SIDEWAYS_ROTATION} {center_x} {top_y})\">{markup}</g>"
            ));
        } else {
            self.svg.push_str(&markup);
        }
    }
}

fn vertical_text_origin(
    text: &str,
    center_x: f32,
    baseline: f32,
    width: f32,
    style: &CssStyle,
    sideways: bool,
) -> (f32, f32) {
    if sideways {
        (center_x, baseline - style.line_height / 2.0)
    } else {
        (
            center_x - width / 2.0 + upright_center_offset(text, style),
            baseline,
        )
    }
}

fn upright_center_offset(text: &str, style: &CssStyle) -> f32 {
    let primary = vertical_font_metrics("M", style);
    let fallback = vertical_font_metrics(text, style);
    match (primary, fallback) {
        (Some(primary), Some(fallback)) => {
            central_baseline_rounding(style.line_height, primary.0 + primary.1)
                + fallback_baseline_adjustment(primary, fallback)
        }
        _ => 0.0,
    }
}

fn vertical_font_metrics(text: &str, style: &CssStyle) -> Option<(f32, f32)> {
    SvgRasterizeOps::html_line_metrics(
        text,
        style.used_font_family(),
        style.font_size,
        style.font_weight,
        style.italic,
    )
    .map(|(ascent, descent)| (ascent.round(), descent.round()))
}

fn fallback_baseline_adjustment(primary: (f32, f32), fallback: (f32, f32)) -> f32 {
    /* WHY: ChromiumのShapeResultBloberizerは直立runのalphabetic baselineを
    fallback faceのcentral baselineへ移す。親fontのbaselineとの差も維持する。 */
    (fallback.0 - fallback.1 - primary.0 + primary.1) / 2.0
}

fn central_baseline_rounding(line_height: f32, font_height: f32) -> f32 {
    /* WHY: CSS縦書きの中央ベースラインは半leadingを物理左側で切り捨て、小数行高のglyph中心を維持する。 */
    let leading = (line_height - font_height) / 2.0;
    leading - leading.floor()
}
