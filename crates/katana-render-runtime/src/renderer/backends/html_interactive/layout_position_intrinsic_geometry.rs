use super::super::style::{CssStyle, CssTaffyLengthAuto};
use super::super::types::UsedBorderBox;
use super::taffy::PositionedLeafLayout;
use taffy::prelude::Display;

const TOP: usize = 0;
const RIGHT: usize = 1;
const BOTTOM: usize = 2;
const LEFT: usize = 3;

pub(super) fn supports_intrinsic_positioning(style: &CssStyle) -> bool {
    let left = explicit_inset(style, LEFT, style.inset_left);
    let right = explicit_inset(style, RIGHT, style.inset_right);
    style.display == Display::Block
        && style.width.is_none()
        && (left || right)
        && [
            style.margin_left,
            style.margin_right,
            style.margin_top,
            style.margin_bottom,
        ]
        .into_iter()
        .all(|margin| margin == 0.0)
        && !style.margin_left_auto
        && !style.margin_right_auto
        && !style.margin_top_auto
        && !style.margin_bottom_auto
}

pub(super) fn stretches_block_axis(style: &CssStyle) -> bool {
    explicit_inset(style, TOP, style.inset_top)
        && explicit_inset(style, BOTTOM, style.inset_bottom)
}

fn explicit_inset(style: &CssStyle, index: usize, fallback: Option<f32>) -> bool {
    fallback.is_some()
        || matches!(
            style.taffy_box_overrides.inset[index],
            Some(CssTaffyLengthAuto::Length(_))
        )
}

pub(super) fn used_border_box_from_taffy(layout: PositionedLeafLayout) -> UsedBorderBox {
    let padding_x = layout.x + layout.border.left;
    let padding_y = layout.y + layout.border.top;
    let padding_width = (layout.width - layout.border.left - layout.border.right).max(0.0);
    let padding_height = (layout.height - layout.border.top - layout.border.bottom).max(0.0);
    UsedBorderBox {
        x: layout.x,
        y: layout.y,
        width: layout.width,
        height: layout.height,
        padding_x,
        padding_y,
        padding_width,
        padding_height,
        content_x: padding_x + layout.padding.left,
        content_y: padding_y + layout.padding.top,
        content_width: (padding_width - layout.padding.left - layout.padding.right).max(0.0),
        content_height: (padding_height - layout.padding.top - layout.padding.bottom).max(0.0),
        margin_bottom: layout.margin.bottom,
    }
}
