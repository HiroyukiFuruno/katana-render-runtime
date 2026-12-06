use super::{CssStyle, HtmlLayoutRenderer, text_baseline_offset, text_width};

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
        let (x, y) = if sideways {
            (center_x, baseline - style.line_height / 2.0)
        } else {
            (center_x - width / 2.0, baseline)
        };
        let markup = self.text_line_markup(text, x, y, style, width);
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
