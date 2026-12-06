use super::super::constants::MIN_LAYOUT_WIDTH;
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::{CssStyle, CssTextAlign};
use super::InlineMeasurement;
use super::state::InlineFlowState;

struct InlinePaintContext<'a> {
    initial_x: f32,
    initial_y: f32,
    inline: &'a InlineFlowState,
    paint_style: &'a CssStyle,
}

impl InlinePaintContext<'_> {
    fn line_origin(&self, index: usize) -> (f32, f32) {
        let x = if index == 0 {
            self.initial_x
        } else {
            self.inline.x
        };
        let y = self.initial_y + self.inline.line_advance(index, self.paint_style);
        (x, y)
    }

    fn line_style(&self, index: usize, inline_end: bool) -> CssStyle {
        let mut style = self.inline.text_line_style(index, self.paint_style);
        if !inline_end {
            style.inline_following_text = None;
        }
        style
    }
}

impl HtmlLayoutRenderer {
    pub(super) fn paint_inline_lines(
        &mut self,
        lines: &[String],
        initial_x: f32,
        initial_y: f32,
        style: &CssStyle,
        inline: &InlineFlowState,
    ) {
        let mut paint_style = style.clone();
        paint_style.text_align = CssTextAlign::Start;
        paint_style.text_baseline_offset = inline.baseline_offset;
        paint_style.line_height = inline.line_height.unwrap_or(style.line_height);
        let context = InlinePaintContext {
            initial_x,
            initial_y,
            inline,
            paint_style: &paint_style,
        };
        for (index, line) in lines.iter().enumerate() {
            self.paint_inline_line(line, index, &context, index + 1 == lines.len());
        }
    }

    fn paint_inline_line(
        &mut self,
        line: &str,
        index: usize,
        context: &InlinePaintContext<'_>,
        inline_end: bool,
    ) {
        let (line_x, line_y) = context.line_origin(index);
        let (leading_width, visible_line) =
            InlineMeasurement::visible_line(line, context.paint_style);
        let line_x = line_x + leading_width;
        let style = context.line_style(index, inline_end);
        let visible_line = visible_line.to_string();
        self.record_inline_fragment(
            line_x,
            line_y,
            InlineMeasurement::text_width(&visible_line, &style),
            style.line_height,
        );
        if visible_line.is_empty() {
            return;
        }
        self.paint_text_lines(
            std::slice::from_ref(&visible_line),
            line_x,
            (context.inline.x + context.inline.width - line_x).max(MIN_LAYOUT_WIDTH),
            line_y + style.font_size,
            &style,
        );
    }
}
