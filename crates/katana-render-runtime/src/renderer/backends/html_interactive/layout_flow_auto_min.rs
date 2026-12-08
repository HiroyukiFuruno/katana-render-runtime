use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout_flow_axis::logical_flex_direction;
use super::super::style::{CssBoxSizing, CssOverflowAxis, CssStyle};
use super::intrinsic::min_content_text_width;
use taffy::prelude::Display;
use taffy::style::FlexDirection;

pub(in super::super) fn automatic_row_min_width(
    node: &HtmlDocumentNode,
    style: &CssStyle,
    parent: &CssStyle,
    available_width: f32,
) -> Option<f32> {
    if !uses_automatic_min_width(style, parent) {
        return None;
    }
    let min_content = min_content_text_width(node, style);
    let limited = style
        .explicit_width(available_width)
        .map_or(min_content, |width| min_content.min(width));
    let limited = style.max_width.map_or(limited, |width| {
        limited.min(style.outer_width(width.resolve(available_width)))
    });
    Some(match style.box_sizing {
        CssBoxSizing::ContentBox => style.content_width(limited),
        CssBoxSizing::BorderBox => limited,
    })
}

fn uses_automatic_min_width(style: &CssStyle, parent: &CssStyle) -> bool {
    parent.display == Display::Flex
        && matches!(
            logical_flex_direction(parent),
            FlexDirection::Row | FlexDirection::RowReverse
        )
        && style.min_width.is_none()
        && matches!(
            style.computed_overflow_axes(),
            (
                CssOverflowAxis::Visible | CssOverflowAxis::Clip,
                CssOverflowAxis::Visible | CssOverflowAxis::Clip
            )
        )
}
