use super::super::style::{CssLength, CssStyle, CssTaffyLengthAuto};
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
        && supported_inline_size(style)
        && (left || right)
        && typed_or_zero_margins(style)
}

fn supported_inline_size(style: &CssStyle) -> bool {
    !style.width_min_content && matches!(style.width, None | Some(CssLength::Px(_)))
}

fn typed_or_zero_margins(style: &CssStyle) -> bool {
    [
        (TOP, style.margin_top, style.margin_top_auto),
        (RIGHT, style.margin_right, style.margin_right_auto),
        (BOTTOM, style.margin_bottom, style.margin_bottom_auto),
        (LEFT, style.margin_left, style.margin_left_auto),
    ]
    .into_iter()
    .all(|(index, margin, auto)| {
        style.taffy_box_overrides.margin[index].is_some() || auto || margin == 0.0
    })
}

pub(super) fn stretches_block_axis(style: &CssStyle) -> bool {
    explicit_inset(style, TOP, style.inset_top) && explicit_inset(style, BOTTOM, style.inset_bottom)
}

pub(super) fn uses_static_block_position(style: &CssStyle) -> bool {
    !explicit_inset(style, TOP, style.inset_top)
        && !explicit_inset(style, BOTTOM, style.inset_bottom)
}

fn explicit_inset(style: &CssStyle, index: usize, fallback: Option<f32>) -> bool {
    fallback.is_some()
        || matches!(
            style.taffy_box_overrides.inset[index],
            Some(CssTaffyLengthAuto::Length(_))
        )
}

pub(super) fn used_border_box_from_taffy(layout: PositionedLeafLayout) -> UsedBorderBox {
    UsedBorderBox::from_taffy_edges(
        layout.x,
        layout.y,
        layout.width,
        layout.height,
        layout.padding,
        layout.border,
        layout.margin.bottom,
    )
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, supports_intrinsic_positioning};

    #[test]
    fn explicit_px_width_with_percentage_and_auto_margins_is_supported() {
        let style = CssStyle::from_element(
            "div",
            &[(
                "style".to_string(),
                "position:absolute;left:10%;right:10%;top:10%;width:100px;height:20px;margin:5% auto"
                    .to_string(),
            )],
            &CssStyle::browser_default(),
        );

        assert!(supports_intrinsic_positioning(&style));
    }
}
