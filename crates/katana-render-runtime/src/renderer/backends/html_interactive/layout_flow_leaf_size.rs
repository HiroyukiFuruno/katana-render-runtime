use super::super::style::{CssBoxSizing, CssLength, CssStyle};
use taffy::style::{Dimension, LengthPercentageAuto};
use taffy::style_helpers::{auto, length};

pub(super) fn resolved_leaf_content_height(style: &CssStyle, outer_height: f32) -> f32 {
    match style.box_sizing {
        CssBoxSizing::ContentBox => style.content_height(outer_height),
        CssBoxSizing::BorderBox => outer_height,
    }
}

pub(super) fn initial_leaf_width(style: &CssStyle, outer_width: f32) -> Dimension {
    if style.box_sizing == CssBoxSizing::BorderBox {
        return length(outer_width);
    }
    style
        .width
        .map(dimension)
        .unwrap_or_else(|| initial_content_dimension(style.content_width(outer_width), style))
}

pub(super) fn initial_leaf_height(style: &CssStyle, outer_height: f32) -> Dimension {
    if style.box_sizing == CssBoxSizing::BorderBox {
        return length(outer_height);
    }
    style.taffy_box_overrides.block_size[0].map_or_else(
        || {
            style.height.map_or_else(
                || initial_content_dimension(style.content_height(outer_height), style),
                length,
            )
        },
        dimension,
    )
}

pub(super) fn initial_leaf_minimum_width(
    style: &CssStyle,
    available_width: f32,
) -> LengthPercentageAuto {
    if style.box_sizing == CssBoxSizing::ContentBox {
        return style.min_width.map_or_else(auto, length_percentage_auto);
    }
    style
        .minimum_outer_width(available_width)
        .map_or_else(auto, length)
}

pub(super) fn initial_leaf_minimum_height(
    style: &CssStyle,
    measured_height: f32,
) -> LengthPercentageAuto {
    if style.box_sizing == CssBoxSizing::BorderBox {
        return length(leaf_minimum_height(style, measured_height));
    }
    style.taffy_box_overrides.block_size[1].map_or_else(
        || content_box_minimum_height(style, measured_height),
        length_percentage_auto,
    )
}

pub(super) fn initial_leaf_flex_basis(style: &CssStyle, available_width: f32) -> Dimension {
    let Some(basis) = style.flex_basis else {
        return auto();
    };
    if style.box_sizing == CssBoxSizing::ContentBox {
        return dimension(basis);
    }
    match basis {
        CssLength::Px(value) => length(style.flex_basis_outer_width(value)),
        CssLength::Percent(value) => length(style.flex_basis_outer_width(available_width * value)),
    }
}

pub(super) fn leaf_minimum_height(style: &CssStyle, measured_height: f32) -> f32 {
    if style.automatic_min_height {
        measured_height
    } else {
        style.minimum_outer_height() + style.margin_top + style.margin_bottom
    }
    .max(0.0)
}

fn content_box_minimum_height(style: &CssStyle, measured_height: f32) -> LengthPercentageAuto {
    if style.automatic_min_height && has_percentage_padding(style) {
        auto()
    } else if style.automatic_min_height {
        length(style.content_height(measured_height))
    } else {
        length(style.min_height)
    }
}

fn initial_content_dimension(value: f32, style: &CssStyle) -> Dimension {
    if has_percentage_padding(style) {
        auto()
    } else {
        length(value)
    }
}

fn has_percentage_padding(style: &CssStyle) -> bool {
    style
        .taffy_box_overrides
        .padding
        .iter()
        .any(|padding| matches!(padding, Some(CssLength::Percent(_))))
}

fn dimension(value: CssLength) -> Dimension {
    match value {
        CssLength::Px(value) => Dimension::length(value),
        CssLength::Percent(value) => Dimension::percent(value),
    }
}

fn length_percentage_auto(value: CssLength) -> LengthPercentageAuto {
    match value {
        CssLength::Px(value) => LengthPercentageAuto::length(value),
        CssLength::Percent(value) => LengthPercentageAuto::percent(value),
    }
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, LengthPercentageAuto, initial_leaf_minimum_width};

    #[test]
    fn content_box_flex_leaf_preserves_percentage_minimum_width() {
        let style = CssStyle::from_attributes(
            &[("style".into(), "min-width:35%".into())],
            &CssStyle::browser_default(),
        );
        assert_eq!(
            initial_leaf_minimum_width(&style, 200.0),
            LengthPercentageAuto::percent(0.35)
        );
    }
}
