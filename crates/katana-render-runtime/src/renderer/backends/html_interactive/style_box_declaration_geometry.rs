use crate::renderer::backends::html_interactive::style::CssStyle;
use crate::renderer::backends::html_interactive::style::value::{
    box_sides, css_resolved_px, expand_box_values, split_top_level_whitespace,
};
use crate::renderer::backends::html_interactive::style::{
    BOX_EDGE_COUNT, BoxSide, CssLength, CssTaffyLengthAuto,
};

#[derive(Clone, Copy)]
struct MarginValue {
    length: f32,
    auto: bool,
}

impl CssStyle {
    pub(crate) fn apply_margin_property(&mut self, name: &str, value: &str) {
        match name {
            "margin" => self.apply_margin(value),
            "margin-top" => {
                self.apply_margin_side(BoxSide::Top, value);
            }
            "margin-right" => {
                self.apply_margin_side(BoxSide::Right, value);
            }
            "margin-bottom" => {
                self.apply_margin_side(BoxSide::Bottom, value);
            }
            "margin-left" => {
                self.apply_margin_side(BoxSide::Left, value);
            }
            _ => {}
        }
    }

    pub(super) fn apply_padding(&mut self, value: &str) -> bool {
        if let Some([top, right, bottom, left]) = box_sides(
            value,
            self.font_size,
            self.viewport_width,
            self.viewport_height,
            false,
        ) {
            self.padding_top = top;
            self.padding_right = right;
            self.padding_bottom = bottom;
            self.padding_left = left;
            self.taffy_box_overrides.padding = [None; BOX_EDGE_COUNT];
            return true;
        }
        let Some(values) = self.bridge_box_sides(value, false) else {
            return false;
        };
        if values
            .iter()
            .any(|value| matches!(value, CssLength::Percent(_)))
        {
            self.taffy_box_overrides.padding = values.map(Some);
        }
        true
    }

    fn apply_margin(&mut self, value: &str) {
        let values = split_top_level_whitespace(value)
            .into_iter()
            .map(|value| self.margin_value(value))
            .collect::<Option<Vec<_>>>();
        let Some(values) = values.and_then(expand_margin_values) else {
            let Some(values) = self.bridge_margin_sides(value) else {
                return;
            };
            if values
                .iter()
                .any(|value| matches!(value, CssTaffyLengthAuto::Length(CssLength::Percent(_))))
            {
                self.apply_bridge_margin_sides(values);
                self.taffy_box_overrides.margin = values.map(Some);
            }
            return;
        };
        let [top, right, bottom, left] = values;
        self.margin_top = top.length;
        self.margin_right = right.length;
        self.margin_bottom = bottom.length;
        self.margin_left = left.length;
        self.margin_top_auto = top.auto;
        self.margin_right_auto = right.auto;
        self.margin_bottom_auto = bottom.auto;
        self.margin_left_auto = left.auto;
        self.taffy_box_overrides.margin = [None; BOX_EDGE_COUNT];
    }

    pub(super) fn apply_padding_side(&mut self, side: BoxSide, value: &str) -> bool {
        if let Some(length) = self.box_length(value, false) {
            match side {
                BoxSide::Top => self.padding_top = length,
                BoxSide::Right => self.padding_right = length,
                BoxSide::Bottom => self.padding_bottom = length,
                BoxSide::Left => self.padding_left = length,
            }
            self.taffy_box_overrides.padding[side as usize] = None;
            true
        } else if let Some(CssLength::Percent(percent)) = self.bridge_box_length(value, false) {
            self.taffy_box_overrides.padding[side as usize] = Some(CssLength::Percent(percent));
            true
        } else {
            false
        }
    }

    fn apply_margin_side(&mut self, side: BoxSide, value: &str) {
        if let Some(value) = self.margin_value(value) {
            match side {
                BoxSide::Top => {
                    (self.margin_top, self.margin_top_auto) = (value.length, value.auto)
                }
                BoxSide::Right => {
                    (self.margin_right, self.margin_right_auto) = (value.length, value.auto)
                }
                BoxSide::Bottom => {
                    (self.margin_bottom, self.margin_bottom_auto) = (value.length, value.auto)
                }
                BoxSide::Left => {
                    (self.margin_left, self.margin_left_auto) = (value.length, value.auto)
                }
            }
            self.taffy_box_overrides.margin[side as usize] = None;
        } else if let Some(value) = self.bridge_margin_value(value)
            && matches!(value, CssTaffyLengthAuto::Length(CssLength::Percent(_)))
        {
            self.apply_bridge_margin_side(side, value);
            self.taffy_box_overrides.margin[side as usize] = Some(value);
        }
    }

    fn apply_bridge_margin_sides(&mut self, values: [CssTaffyLengthAuto; BOX_EDGE_COUNT]) {
        for (side, value) in BoxSide::ALL.into_iter().zip(values) {
            self.apply_bridge_margin_side(side, value);
        }
    }

    fn apply_bridge_margin_side(&mut self, side: BoxSide, value: CssTaffyLengthAuto) {
        let (length, auto) = match value {
            CssTaffyLengthAuto::Auto => (0.0, true),
            CssTaffyLengthAuto::Length(CssLength::Px(length)) => (length, false),
            CssTaffyLengthAuto::Length(CssLength::Percent(_)) => (0.0, false),
        };
        match side {
            BoxSide::Top => (self.margin_top, self.margin_top_auto) = (length, auto),
            BoxSide::Right => (self.margin_right, self.margin_right_auto) = (length, auto),
            BoxSide::Bottom => (self.margin_bottom, self.margin_bottom_auto) = (length, auto),
            BoxSide::Left => (self.margin_left, self.margin_left_auto) = (length, auto),
        }
    }

    fn margin_value(&self, value: &str) -> Option<MarginValue> {
        const AUTO_LENGTH: f32 = 0.0;

        if value.trim().eq_ignore_ascii_case("auto") {
            return Some(MarginValue {
                length: AUTO_LENGTH,
                auto: true,
            });
        }
        self.box_length(value, true).map(|length| MarginValue {
            length,
            auto: false,
        })
    }

    pub(crate) fn box_length(&self, value: &str, signed: bool) -> Option<f32> {
        css_resolved_px(
            value,
            self.font_size,
            self.viewport_width,
            self.viewport_height,
            signed,
        )
    }
}

fn expand_margin_values(values: Vec<MarginValue>) -> Option<[MarginValue; BOX_EDGE_COUNT]> {
    expand_box_values(&values)
}

#[cfg(test)]
mod tests {
    use super::MarginValue;
    use super::expand_box_values;
    use super::expand_margin_values;
    use super::{BoxSide, CssLength, CssStyle, CssTaffyLengthAuto};

    type BoxShorthandCase<'a> = (&'a [i32], Option<[i32; 4]>);

    #[test]
    fn percentage_padding_keeps_taffy_overrides() {
        let mut style = CssStyle::browser_default();
        assert!(style.apply_padding("10% 20%"));
        assert_eq!(
            style.taffy_box_overrides.padding[0],
            Some(CssLength::Percent(0.1))
        );
        assert!(style.apply_padding_side(BoxSide::Right, "25%"));
        assert_eq!(
            style.taffy_box_overrides.padding[1],
            Some(CssLength::Percent(0.25))
        );
        assert!(!style.apply_padding_side(BoxSide::Bottom, "invalid"));
    }

    #[test]
    fn percentage_margin_keeps_taffy_overrides() {
        let mut style = CssStyle::browser_default();
        style.apply_margin_property("margin", "auto 10%");
        assert!(style.margin_top_auto);
        assert_eq!(
            style.taffy_box_overrides.margin[1],
            Some(CssTaffyLengthAuto::Length(CssLength::Percent(0.1)))
        );
        style.apply_margin_property("margin-left", "25%");
        assert_eq!(
            style.taffy_box_overrides.margin[3],
            Some(CssTaffyLengthAuto::Length(CssLength::Percent(0.25)))
        );
        style.apply_margin_property("margin", "auto 2px 10%");
        assert!(style.margin_top_auto);
        assert_eq!(style.margin_right, 2.0);
        assert_eq!(style.margin_left, 2.0);
    }

    #[test]
    fn box_shorthand_expands_zero_through_five_values() {
        let cases: [BoxShorthandCase<'_>; 6] = [
            (&[], None),
            (&[1], Some([1, 1, 1, 1])),
            (&[1, 2], Some([1, 2, 1, 2])),
            (&[1, 2, 3], Some([1, 2, 3, 2])),
            (&[1, 2, 3, 4], Some([1, 2, 3, 4])),
            (&[1, 2, 3, 4, 5], None),
        ];
        for (values, expected) in cases {
            assert_eq!(expand_box_values(values), expected);
        }
    }

    fn margin(length: f32) -> MarginValue {
        MarginValue {
            length,
            auto: false,
        }
    }

    fn must_expand(values: Vec<MarginValue>) -> [MarginValue; 4] {
        let expanded = expand_margin_values(values);
        assert!(expanded.is_some());
        let mut values = expanded.into_iter().collect::<Vec<_>>();
        values.remove(0)
    }

    #[test]
    fn two_value_shorthand_expands_to_horizontal_and_vertical_pairs() {
        let resolved = must_expand(vec![margin(1.0), margin(2.0)]);

        assert_eq!(resolved[0].length, 1.0);
        assert_eq!(resolved[1].length, 2.0);
        assert_eq!(resolved[2].length, 1.0);
        assert_eq!(resolved[3].length, 2.0);
        assert!(!resolved[0].auto && !resolved[1].auto && !resolved[2].auto && !resolved[3].auto);
    }

    #[test]
    fn three_value_shorthand_expands_to_top_horizontal_and_bottom() {
        let resolved = must_expand(vec![margin(1.0), margin(2.0), margin(3.0)]);

        assert_eq!(resolved[0].length, 1.0);
        assert_eq!(resolved[1].length, 2.0);
        assert_eq!(resolved[2].length, 3.0);
        assert_eq!(resolved[3].length, 2.0);
        assert!(!resolved[0].auto && !resolved[1].auto && !resolved[2].auto && !resolved[3].auto);
    }

    #[test]
    fn applies_margin_shorthand_to_all_sides_when_single_value_is_given() {
        let resolved = must_expand(vec![margin(5.0)]);

        assert_eq!(resolved[0].length, 5.0);
        assert_eq!(resolved[1].length, 5.0);
        assert_eq!(resolved[2].length, 5.0);
        assert_eq!(resolved[3].length, 5.0);
        assert!(!resolved[0].auto && !resolved[1].auto && !resolved[2].auto && !resolved[3].auto);
    }
}
