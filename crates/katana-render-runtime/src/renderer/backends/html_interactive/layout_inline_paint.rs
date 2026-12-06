use super::super::constants::MIN_LAYOUT_WIDTH;
use super::super::document::WrappedTextLine;
use super::super::layout::HtmlLayoutRenderer;
use super::super::layout_paint_lines::{justification_spacing, text_baseline_offset};
use super::super::style::{CssStyle, CssTextAlign};
use super::InlineMeasurement;
use super::state::InlineFlowState;

struct InlinePaintContext<'a> {
    initial_x: f32,
    initial_y: f32,
    inline: &'a InlineFlowState,
    paint_style: &'a CssStyle,
    wrapped_single_run_alignment: Option<CssTextAlign>,
    justify_single_run: bool,
}

impl<'a> InlinePaintContext<'a> {
    fn new(
        initial_x: f32,
        initial_y: f32,
        inline: &'a InlineFlowState,
        paint_style: &'a CssStyle,
        style: &CssStyle,
        line_count: usize,
    ) -> InlinePaintContext<'a> {
        let single = !inline.has_items && inline.has_single_text_run();
        let justify_single =
            !inline.has_items && (inline.has_single_text_run() || inline.supports_run_alignment());
        Self {
            initial_x,
            initial_y,
            inline,
            paint_style,
            wrapped_single_run_alignment: (line_count > 1
                && single
                && matches!(style.text_align, CssTextAlign::Center | CssTextAlign::End))
            .then_some(style.text_align),
            justify_single_run: justify_single,
        }
    }

    fn alignment_offset(text_align: CssTextAlign, available: f32, line_width: f32) -> f32 {
        let remaining = (available - line_width).max(0.0);
        match text_align {
            CssTextAlign::Start => 0.0,
            CssTextAlign::Center => remaining / 2.0,
            CssTextAlign::End => remaining,
            CssTextAlign::Justify => 0.0,
        }
    }

    fn line_origin(&self, index: usize, line_width: f32) -> (f32, f32) {
        let x = if index == 0 {
            self.initial_x
        } else {
            self.inline.x
        };
        let (x, alignment) = match self.wrapped_single_run_alignment {
            Some(align) => (
                self.inline.x,
                Self::alignment_offset(align, self.inline.width, line_width),
            ),
            None => (x, 0.0),
        };
        let alignment = alignment + self.inline.mixed_line_offset(index);
        let y = self.initial_y + self.inline.line_advance(index, self.paint_style);
        (x + alignment, y)
    }

    fn line_style(&self, index: usize, inline_end: bool) -> CssStyle {
        let mut style = self.inline.text_line_style(index, self.paint_style);
        if !inline_end {
            style.inline_following_text = None;
        }
        style
    }

    fn line_spacing(
        &self,
        line: &WrappedTextLine,
        visible: &str,
        style: &CssStyle,
        x: f32,
        width: f32,
    ) -> (Option<f32>, f32) {
        let available = (self.inline.x + self.inline.width - x).max(MIN_LAYOUT_WIDTH);
        let extra = self
            .justify_single_run
            .then(|| justification_spacing(line, visible, style, available, width))
            .flatten();
        (
            extra,
            width + extra.unwrap_or(0.0) * visible.matches(' ').count() as f32,
        )
    }
}

impl HtmlLayoutRenderer {
    pub(super) fn paint_inline_lines(
        &mut self,
        lines: &[WrappedTextLine],
        initial_x: f32,
        initial_y: f32,
        style: &CssStyle,
        inline: &InlineFlowState,
    ) {
        let paint_style = inline_paint_style(style, inline);
        let context = InlinePaintContext::new(
            initial_x,
            initial_y,
            inline,
            &paint_style,
            style,
            lines.len(),
        );
        for (index, line) in lines.iter().enumerate() {
            self.paint_inline_line(line, index, &context, index + 1 == lines.len());
        }
    }

    fn paint_inline_line(
        &mut self,
        line: &WrappedTextLine,
        index: usize,
        context: &InlinePaintContext<'_>,
        inline_end: bool,
    ) {
        let (leading_width, visible_line) =
            InlineMeasurement::visible_line(&line.text, context.paint_style);
        let style = context.line_style(index, inline_end);
        let line_width = InlineMeasurement::text_width(visible_line, &style);
        let (line_x, line_y) = context.line_origin(index, line_width + leading_width);
        let line_x = line_x + leading_width;
        if visible_line.is_empty() {
            self.record_inline_fragment(line_x, line_y, line_width, style.line_height);
            return;
        }
        let (extra, expanded_width) =
            context.line_spacing(line, visible_line, &style, line_x, line_width);
        self.record_inline_fragment(line_x, line_y, expanded_width, style.line_height);
        self.paint_text_line_with_word_spacing(
            visible_line,
            line_x,
            line_y + text_baseline_offset(visible_line, &style),
            &style,
            line_width,
            extra,
        );
    }
}

fn inline_paint_style(style: &CssStyle, inline: &InlineFlowState) -> CssStyle {
    let mut paint_style = style.clone();
    paint_style.text_align = if style.text_align == CssTextAlign::Justify {
        CssTextAlign::Justify
    } else {
        CssTextAlign::Start
    };
    paint_style.text_baseline_offset = inline.baseline_offset;
    paint_style.line_height = inline.line_height.unwrap_or(style.line_height);
    paint_style
}
