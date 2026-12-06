use super::{TEXT_FIT_EPSILON, should_defer_unbreakable_line, take_styled_line};
use crate::renderer::backends::html_interactive::constants::MIN_LAYOUT_WIDTH;
use crate::renderer::backends::html_interactive::style::{CssStyle, CssWhiteSpace};
use crate::renderer::backends::html_interactive::text_measurement_diagnostic::{
    record_wrap_timing, start_wrap_timing,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum WrappedLineBreak {
    SoftWrap,
    ForcedBreak,
    ParagraphEnd,
}

#[derive(Debug, Clone, PartialEq)]
pub(in crate::renderer::backends::html_interactive) struct WrappedTextLine {
    pub(in crate::renderer::backends::html_interactive) text: String,
    pub(in crate::renderer::backends::html_interactive) break_kind: WrappedLineBreak,
}

pub(in crate::renderer::backends::html_interactive) fn wrap_text_with_style_metadata(
    text: &str,
    width: f32,
    style: &CssStyle,
) -> Vec<WrappedTextLine> {
    wrap_text_with_initial_width_metadata(text, width, width, style)
}

pub(in crate::renderer::backends::html_interactive) fn wrap_text_with_initial_width_metadata(
    text: &str,
    initial_width: f32,
    continuing_width: f32,
    style: &CssStyle,
) -> Vec<WrappedTextLine> {
    if text.is_empty() {
        return Vec::new();
    }
    if style.white_space == CssWhiteSpace::NoWrap {
        let line_count = text.split_terminator('\n').count();
        return super::explicit_text_lines(text)
            .into_iter()
            .enumerate()
            .map(|(index, text)| WrappedTextLine {
                text,
                break_kind: if index + 1 < line_count {
                    WrappedLineBreak::ForcedBreak
                } else {
                    WrappedLineBreak::ParagraphEnd
                },
            })
            .collect();
    }
    wrap_normal_text_metadata(text, initial_width, continuing_width, style)
}

fn wrap_normal_text_metadata(
    text: &str,
    initial_width: f32,
    continuing_width: f32,
    style: &CssStyle,
) -> Vec<WrappedTextLine> {
    let started = start_wrap_timing();
    let lines = wrap_normal_text_body_metadata(text, initial_width, continuing_width, style);
    record_wrap_timing(started);
    lines
}

fn wrap_normal_text_body_metadata(
    text: &str,
    initial_width: f32,
    continuing_width: f32,
    style: &CssStyle,
) -> Vec<WrappedTextLine> {
    let mut lines = Vec::new();
    let mut remaining = text;
    let mut width = initial_width.max(MIN_LAYOUT_WIDTH);
    while !remaining.is_empty() {
        if width + TEXT_FIT_EPSILON < continuing_width
            && should_defer_unbreakable_line(remaining, width, continuing_width, style)
        {
            lines.push(WrappedTextLine {
                text: String::new(),
                break_kind: WrappedLineBreak::SoftWrap,
            });
            width = continuing_width.max(MIN_LAYOUT_WIDTH);
            continue;
        }
        let (line, consumed) = take_styled_line(remaining, width, style);
        lines.push(WrappedTextLine {
            text: line,
            break_kind: classify_break(remaining, consumed),
        });
        remaining = &remaining[consumed..];
        width = continuing_width.max(MIN_LAYOUT_WIDTH);
    }
    lines
}

fn classify_break(remaining: &str, consumed: usize) -> WrappedLineBreak {
    if remaining[..consumed].contains('\n') {
        WrappedLineBreak::ForcedBreak
    } else if consumed >= remaining.len() {
        WrappedLineBreak::ParagraphEnd
    } else {
        WrappedLineBreak::SoftWrap
    }
}
