use super::style::{CssStyle, CssWritingMode};
use taffy::style::FlexDirection;

pub(super) fn logical_flex_direction(style: &CssStyle) -> FlexDirection {
    if style.text_flow.writing_mode == CssWritingMode::HorizontalTb {
        return style.flex_direction;
    }
    match style.flex_direction {
        FlexDirection::Row => FlexDirection::Column,
        FlexDirection::RowReverse => FlexDirection::ColumnReverse,
        FlexDirection::Column => FlexDirection::Row,
        FlexDirection::ColumnReverse => FlexDirection::RowReverse,
    }
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, CssWritingMode, FlexDirection, logical_flex_direction};

    #[test]
    fn vertical_flex_preserves_logical_axis_and_reversal() {
        for (authored, physical) in [
            (FlexDirection::Row, FlexDirection::Column),
            (FlexDirection::RowReverse, FlexDirection::ColumnReverse),
            (FlexDirection::Column, FlexDirection::Row),
            (FlexDirection::ColumnReverse, FlexDirection::RowReverse),
        ] {
            let mut style = CssStyle {
                flex_direction: authored,
                ..CssStyle::browser_default()
            };
            assert_eq!(logical_flex_direction(&style), authored);
            style.text_flow.writing_mode = CssWritingMode::VerticalLr;
            assert_eq!(logical_flex_direction(&style), physical);
            style.text_flow.writing_mode = CssWritingMode::VerticalRl;
            assert_eq!(logical_flex_direction(&style), physical);
        }
    }
}
