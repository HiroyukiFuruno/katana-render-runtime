use super::document::{WrappedLineBreak, WrappedTextLine};
use super::layout::HtmlLayoutRenderer;
use super::style::{CssStyle, CssTextAlign};
use super::text_metrics::text_width;
use crate::markdown::svg_rasterize::SvgRasterizeOps;

#[path = "layout_paint_text_markup.rs"]
mod markup;
#[path = "layout_paint_vertical.rs"]
mod vertical;

impl HtmlLayoutRenderer {
    pub(super) fn paint_text_lines(
        &mut self,
        lines: &[String],
        x: f32,
        width: f32,
        baseline_y: f32,
        style: &CssStyle,
    ) {
        for (index, line) in lines.iter().enumerate() {
            /* WHY: 空行は測定やSVG provenanceを作らず、enumerateのindexで行位置は保つ。 */
            if line.is_empty() {
                continue;
            }
            let measured_width = text_width(line, style);
            let offset = text_baseline_offset(line, style);
            self.paint_text_line(
                line,
                aligned_text_x_with_width(x, width, style, measured_width),
                baseline_y - style.font_size + offset + index as f32 * style.line_height,
                style,
                measured_width,
            );
        }
    }

    pub(super) fn paint_wrapped_text_lines(
        &mut self,
        lines: &[WrappedTextLine],
        x: f32,
        width: f32,
        baseline_y: f32,
        style: &CssStyle,
    ) {
        for (index, line) in lines.iter().enumerate() {
            if line.text.is_empty() {
                continue;
            }
            let measured_width = text_width(&line.text, style);
            let extra = justification_spacing(line, &line.text, style, width, measured_width);
            let offset = text_baseline_offset(&line.text, style);
            self.paint_text_line_with_word_spacing(
                &line.text,
                aligned_text_x_with_width(x, width, style, measured_width),
                baseline_y - style.font_size + offset + index as f32 * style.line_height,
                style,
                measured_width,
                extra,
            );
        }
    }

    fn paint_text_line(
        &mut self,
        line: &str,
        x: f32,
        baseline_y: f32,
        style: &CssStyle,
        measured_width: f32,
    ) {
        let x = x - self.scroll_x;
        let y = baseline_y - self.scroll_y;
        let markup = self.text_line_markup(line, x, y, style, measured_width, None);
        let markup = self.generated_html_text_provenance.record(markup);
        self.svg.push_str(&markup);
    }
}

pub(super) fn justification_spacing(
    line: &WrappedTextLine,
    text: &str,
    style: &CssStyle,
    available: f32,
    measured: f32,
) -> Option<f32> {
    if style.text_align != CssTextAlign::Justify
        || line.break_kind != WrappedLineBreak::SoftWrap
        || available <= measured
    {
        return None;
    }
    let spaces = text.matches(' ').count();
    (spaces > 0).then(|| (available - measured) / spaces as f32)
}

impl HtmlLayoutRenderer {
    pub(super) fn paint_text_line_with_word_spacing(
        &mut self,
        line: &str,
        x: f32,
        baseline_y: f32,
        style: &CssStyle,
        measured_width: f32,
        word_spacing: Option<f32>,
    ) {
        let x = x - self.scroll_x;
        let y = baseline_y - self.scroll_y;
        let markup = self.text_line_markup(line, x, y, style, measured_width, word_spacing);
        let markup = self.generated_html_text_provenance.record(markup);
        self.svg.push_str(&markup);
    }
}

pub(super) fn text_baseline_offset(line: &str, style: &CssStyle) -> f32 {
    style.text_baseline_offset.unwrap_or_else(|| {
        SvgRasterizeOps::html_text_baseline_for_text(
            line,
            style.used_font_family(),
            style.font_size,
            style.font_weight,
            style.italic,
            style.line_height,
            style.normal_line_height,
        )
        .unwrap_or(style.font_size)
    })
}

#[cfg(test)]
fn aligned_text_x(line: &str, x: f32, width: f32, style: &CssStyle) -> f32 {
    aligned_text_x_with_width(x, width, style, text_width(line, style))
}

fn aligned_text_x_with_width(x: f32, width: f32, style: &CssStyle, measured_width: f32) -> f32 {
    match style.text_align {
        CssTextAlign::Start => x,
        CssTextAlign::Center => x + (width - measured_width).max(0.0) / 2.0,
        CssTextAlign::End => x + (width - measured_width).max(0.0),
        CssTextAlign::Justify => x,
    }
}

#[cfg(test)]
mod tests {
    use super::super::{
        document::{WrappedLineBreak, WrappedTextLine},
        layout::HtmlLayoutRenderer,
        style::{CssStyle, CssTextAlign},
        text_metrics::text_width,
    };
    use super::aligned_text_x;
    use crate::renderer::backends::html_browser::HtmlBrowserViewport;
    use crate::renderer::backends::html_interactive::tests::first_text_x;
    use std::collections::HashMap;

    #[test]
    fn text_alignment_and_typography_attributes_are_written_to_svg() {
        let viewport = HtmlBrowserViewport {
            width: 400,
            height: 300,
            device_scale_factor: 1.0,
        };
        let mut renderer = HtmlLayoutRenderer::new(viewport, 0.0, &HashMap::new(), None);
        let lines = vec!["（JSC 案件）".to_string(), "x".to_string()];

        let end_style = typography_test_style();
        renderer.paint_text_lines(&lines, 10.0, 120.0, 24.0, &end_style);

        let expected_x = aligned_text_x("（JSC 案件）", 10.0, 120.0, &end_style);
        let text_attr = first_text_x(&renderer.svg);

        assert_eq!(text_attr, Some(expected_x));
        assert!(renderer.svg.contains(" font-weight=\"700\""));
        assert!(renderer.svg.contains(" font-style=\"italic\""));
        assert!(renderer.svg.contains(" text-decoration=\"underline\""));
        assert!(renderer.svg.contains(" dx=\""), "{}", renderer.svg);
        assert!(renderer.svg.contains(" letter-spacing=\"1\""));
        assert!(
            renderer
                .svg
                .contains(" font-feature-settings=\"&quot;palt&quot; 1\"")
        );
    }

    #[test]
    fn justified_soft_wrap_uses_word_spacing_without_text_scaling() {
        let viewport = HtmlBrowserViewport {
            width: 400,
            height: 300,
            device_scale_factor: 1.0,
        };
        let mut renderer = HtmlLayoutRenderer::new(viewport, 0.0, &HashMap::new(), None);
        let mut style = CssStyle::browser_default();
        style.text_align = CssTextAlign::Justify;
        let lines = vec![WrappedTextLine {
            text: "one two".to_string(),
            break_kind: WrappedLineBreak::SoftWrap,
        }];
        renderer.paint_wrapped_text_lines(&lines, 10.0, 120.0, 24.0, &style);
        assert!(renderer.svg.contains(" word-spacing=\""));
        assert!(!renderer.svg.contains("textLength="));
    }

    fn typography_test_style() -> CssStyle {
        let mut style = CssStyle::browser_default();
        style.text_align = CssTextAlign::End;
        style.letter_spacing = 1.0;
        style.font_weight = 700;
        style.italic = true;
        style.underline = true;
        style.font_family =
            "\"Noto Sans JP\", \"Noto Sans CJK JP\", \"Hiragino Sans\", \"Yu Gothic\", sans-serif"
                .to_string();
        style.font_feature_settings = Some(r#""palt" 1"#.to_string());
        style
    }

    #[test]
    fn alignment_center_uses_width_offset_and_start_keeps_origin() {
        let viewport = HtmlBrowserViewport {
            width: 320,
            height: 240,
            device_scale_factor: 1.0,
        };
        let mut renderer = HtmlLayoutRenderer::new(viewport, 0.0, &HashMap::new(), None);
        let mut style = CssStyle::browser_default();
        style.text_align = CssTextAlign::Center;
        let width = 100.0;
        let expected = aligned_text_x("ab", 5.0, width, &style);
        let text_width = text_width("ab", &style);
        assert_eq!(expected, 5.0 + (width - text_width).max(0.0_f32) / 2.0);
        renderer.paint_text_lines(&["ab".to_string()], 5.0, width, 24.0, &style);
        assert!(renderer.svg.contains("<text"));

        let mut start_style = CssStyle::browser_default();
        start_style.text_align = CssTextAlign::Start;
        let expected = aligned_text_x("ab", 5.0, width, &start_style);
        assert_eq!(expected, 5.0);
    }

    #[test]
    fn font_style_helpers_emit_expected_markers() {
        let viewport = HtmlBrowserViewport {
            width: 10,
            height: 180,
            device_scale_factor: 1.0,
        };
        let mut renderer = HtmlLayoutRenderer::new(viewport, 2.0, &HashMap::new(), None);
        let style = CssStyle::browser_default();
        renderer.paint_text_line("hello", 2.0, 12.0, &style, text_width("hello", &style));
        assert!(renderer.svg.contains(" y=\"10\""));
        assert!(renderer.svg.contains(" textLength=\""));
    }
}

#[cfg(test)]
#[path = "layout_paint_lines_empty_tests.rs"]
mod empty_text_tests;
