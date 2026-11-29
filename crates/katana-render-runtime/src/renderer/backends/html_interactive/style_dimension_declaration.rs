use super::value::{expand_box_values, split_top_level_whitespace};
use super::{BLOCK_SIZE_PROPERTY_COUNT, BOX_EDGE_COUNT, CssLength, CssStyle, CssTaffyLengthAuto};

const TOP: usize = 0;
const RIGHT: usize = 1;
const BOTTOM: usize = 2;
const LEFT: usize = 3;

impl CssStyle {
    pub(super) fn apply_dimensions(&mut self, name: &str, value: &str) {
        match name {
            "width" | "min-width" | "max-width" => self.apply_width_dimension(name, value),
            _ => self.apply_block_dimension(name, value),
        }
    }

    fn apply_block_dimension(&mut self, name: &str, value: &str) {
        let is_auto = value.trim().eq_ignore_ascii_case("auto");
        let percentage = self.block_percentage(value);
        let is_length = percentage.is_some() || self.box_length(value, false).is_some();
        let resolved = is_length.then(|| self.block_length(value)).flatten();
        match name {
            "height" => {
                let is_valid = is_auto || is_length;
                self.update_block_percentage_override(0, percentage, is_valid);
                if is_valid {
                    self.explicit_height_auto = is_auto;
                    self.height = resolved;
                }
            }
            "min-height" => {
                self.update_block_percentage_override(1, percentage, is_auto || is_length);
                self.apply_minimum_height(value);
            }
            "max-height" => {
                let clears_maximum = value.trim().eq_ignore_ascii_case("none");
                let is_valid = is_length || clears_maximum;
                self.update_block_percentage_override(2, percentage, is_valid);
                if is_valid {
                    self.max_height = resolved;
                }
            }
            _ => {}
        }
    }

    fn apply_width_dimension(&mut self, name: &str, value: &str) {
        let resolved = CssLength::parse(
            value,
            self.font_size,
            self.viewport_width,
            self.viewport_height,
        );
        match name {
            "width" => {
                let keyword = value.trim();
                let min_content = keyword.eq_ignore_ascii_case("min-content");
                if resolved.is_some() || min_content || keyword.eq_ignore_ascii_case("auto") {
                    self.explicit_width = resolved.is_some() || min_content;
                    self.width_min_content = min_content;
                    self.width = resolved;
                }
            }
            "min-width" => self.min_width = resolved,
            "max-width" => self.max_width = resolved,
            _ => {}
        }
    }

    fn apply_minimum_height(&mut self, value: &str) {
        if value.trim().eq_ignore_ascii_case("auto") {
            self.min_height = 0.0;
            self.automatic_min_height = true;
        } else if let Some(minimum) = self.block_length(value) {
            self.min_height = minimum;
            self.automatic_min_height = false;
        }
    }

    pub(super) fn apply_inset(&mut self, name: &str, value: &str) {
        if name == "inset" {
            if let Some([top, right, bottom, left]) = self.inset_sides(value) {
                self.inset_top = top;
                self.inset_right = right;
                self.inset_bottom = bottom;
                self.inset_left = left;
                self.taffy_box_overrides.inset = [None; BOX_EDGE_COUNT];
                return;
            }
            let Some(values) = self.inset_override_sides(value) else {
                return;
            };
            if values
                .iter()
                .any(|value| matches!(value, CssTaffyLengthAuto::Length(CssLength::Percent(_))))
            {
                self.taffy_box_overrides.inset = values.map(Some);
            }
            return;
        }
        match name {
            "top" => self.apply_inset_side(TOP, value),
            "right" => self.apply_inset_side(RIGHT, value),
            "bottom" => self.apply_inset_side(BOTTOM, value),
            "left" => self.apply_inset_side(LEFT, value),
            _ => {}
        }
    }

    fn inset_sides(&self, value: &str) -> Option<[Option<f32>; BOX_EDGE_COUNT]> {
        let values = split_top_level_whitespace(value)
            .into_iter()
            .map(|value| self.inset_value(value))
            .collect::<Option<Vec<_>>>()?;
        expand_box_values(&values)
    }

    fn inset_value(&self, value: &str) -> Option<Option<f32>> {
        if value.trim().eq_ignore_ascii_case("auto") {
            Some(None)
        } else {
            self.box_length(value, true).map(Some)
        }
    }

    fn apply_inset_side(&mut self, side: usize, value: &str) {
        if let Some(value) = self.inset_value(value) {
            match side {
                TOP => self.inset_top = value,
                RIGHT => self.inset_right = value,
                BOTTOM => self.inset_bottom = value,
                LEFT => self.inset_left = value,
                _ => unreachable!("inset side index is fixed"),
            }
            self.taffy_box_overrides.inset[side] = None;
        } else if let Some(value) = self.inset_override_value(value) {
            if matches!(value, CssTaffyLengthAuto::Length(CssLength::Percent(_))) {
                self.taffy_box_overrides.inset[side] = Some(value);
            }
        }
    }

    fn inset_override_sides(&self, value: &str) -> Option<[CssTaffyLengthAuto; BOX_EDGE_COUNT]> {
        let values = split_top_level_whitespace(value)
            .into_iter()
            .map(|value| self.inset_override_value(value))
            .collect::<Option<Vec<_>>>()?;
        expand_box_values(&values)
    }

    fn inset_override_value(&self, value: &str) -> Option<CssTaffyLengthAuto> {
        if value.trim().eq_ignore_ascii_case("auto") {
            return Some(CssTaffyLengthAuto::Auto);
        }
        if let Some(percent) = value.trim().strip_suffix('%') {
            let percent = percent.trim().parse::<f32>().ok()? / 100.0;
            return (percent.is_finite())
                .then_some(CssTaffyLengthAuto::Length(CssLength::Percent(percent)));
        }
        self.box_length(value, true)
            .map(CssLength::Px)
            .map(CssTaffyLengthAuto::Length)
    }

    fn block_length(&self, value: &str) -> Option<f32> {
        if let Some(CssLength::Percent(percent)) = self.block_percentage(value) {
            return self.percentage_height_basis.map(|basis| basis * percent);
        }
        self.box_length(value, false)
    }

    fn block_percentage(&self, value: &str) -> Option<CssLength> {
        match CssLength::parse(
            value,
            self.font_size,
            self.viewport_width,
            self.viewport_height,
        ) {
            Some(CssLength::Percent(percent)) if percent.is_finite() && percent >= 0.0 => {
                Some(CssLength::Percent(percent))
            }
            _ => None,
        }
    }

    fn update_block_percentage_override(
        &mut self,
        property: usize,
        percentage: Option<CssLength>,
        valid: bool,
    ) {
        if valid && property < BLOCK_SIZE_PROPERTY_COUNT {
            self.taffy_box_overrides.block_size[property] = percentage;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{CssLength, CssStyle};

    #[test]
    fn dimensions_ignore_unknown_names_and_restore_auto_minimum_height() {
        let mut style = CssStyle::browser_default();
        style.apply_width_dimension("unknown", "12px");
        style.min_height = 10.0;

        style.apply_minimum_height("auto");

        assert_eq!(style.min_height, 0.0);
        assert!(style.automatic_min_height);
    }

    #[test]
    fn inset_ignores_invalid_shorthand_and_unknown_longhand() {
        let mut style = CssStyle::browser_default();
        style.apply_inset("inset", "1px 2px 3px 4px 5px");
        style.apply_inset("inline-start", "9px");

        assert!(style.inset_top.is_none());
        assert!(style.inset_left.is_none());
    }

    #[test]
    fn inset_shorthand_expands_auto_and_signed_lengths_atomically() {
        for (value, expected) in [
            ("auto", [None; 4]),
            ("0 auto", [Some(0.0), None, Some(0.0), None]),
            ("auto -2px 3px", [None, Some(-2.0), Some(3.0), Some(-2.0)]),
            ("0 auto 0 0", [Some(0.0), None, Some(0.0), Some(0.0)]),
        ] {
            let mut style = CssStyle::browser_default();
            style.apply_inset("inset", value);
            assert_eq!(insets(&style), expected, "{value}");
            style.apply_inset("inset", "0 auto invalid 0");
            assert_eq!(
                insets(&style),
                expected,
                "invalid shorthand must preserve {value}"
            );
        }
    }

    #[test]
    fn inset_longhand_preserves_invalid_values_and_resets_auto() {
        let mut style = CssStyle::browser_default();
        for name in ["top", "right", "bottom", "left"] {
            style.apply_inset(name, "12px");
            style.apply_inset(name, "invalid");
        }
        assert_eq!(insets(&style), [Some(12.0); 4]);
        for name in ["top", "right", "bottom", "left"] {
            style.apply_inset(name, "AUTO");
        }
        assert_eq!(insets(&style), [None; 4]);
    }

    fn insets(style: &CssStyle) -> [Option<f32>; 4] {
        [
            style.inset_top,
            style.inset_right,
            style.inset_bottom,
            style.inset_left,
        ]
    }

    #[test]
    fn percentage_block_length_rejects_negative_and_non_finite_values() {
        let style = CssStyle::browser_default();

        assert!(style.block_length("-1%").is_none());
        assert!(style.block_length("NaN%").is_none());
    }

    #[test]
    fn minimum_height_updates_value_when_length_is_specified() {
        let mut style = CssStyle::browser_default();
        style.automatic_min_height = true;
        style.min_height = 5.0;

        style.apply_minimum_height("10px");

        assert_eq!(style.min_height, 10.0);
        assert!(!style.automatic_min_height);

        style.apply_minimum_height("invalid");
        assert_eq!(style.min_height, 10.0);
        assert!(!style.automatic_min_height);
    }

    #[test]
    fn maximum_height_none_clears_percentage_provenance_but_invalid_keeps_value() {
        let mut style = CssStyle::browser_default();
        style.apply_dimensions("max-height", "50%");
        assert!(style.taffy_box_overrides.block_size[2].is_some());

        style.apply_dimensions("max-height", "none");
        assert_eq!(style.taffy_box_overrides.block_size[2], None);
        assert_eq!(style.max_height, None);

        style.apply_dimensions("max-height", "40px");
        style.apply_dimensions("max-height", "invalid");
        assert_eq!(style.max_height, Some(40.0));
    }

    #[test]
    fn automatic_block_sizes_clear_percentage_provenance_when_they_are_valid() {
        let mut style = CssStyle::browser_default();

        style.apply_dimensions("height", "50%");
        style.apply_dimensions("height", "auto");
        assert_eq!(style.taffy_box_overrides.block_size[0], None);
        assert!(style.explicit_height_auto);
        assert_eq!(style.height, None);

        style.apply_dimensions("min-height", "50%");
        style.apply_dimensions("min-height", "auto");
        assert_eq!(style.taffy_box_overrides.block_size[1], None);
        assert!(style.automatic_min_height);
    }

    #[test]
    fn invalid_height_and_maximum_auto_preserve_the_previous_declaration() {
        let mut style = CssStyle::browser_default();
        style.apply_dimensions("height", "40px");
        style.apply_dimensions("height", "invalid");
        assert_eq!(style.height, Some(40.0));
        assert!(!style.explicit_height_auto);

        style.percentage_height_basis = Some(200.0);
        style.apply_dimensions("max-height", "50%");
        style.apply_dimensions("max-height", "auto");
        assert_eq!(style.max_height, Some(100.0));
        assert_eq!(
            style.taffy_box_overrides.block_size[2],
            Some(CssLength::Percent(0.5))
        );
    }

    #[test]
    fn invalid_block_sizes_preserve_the_previous_percentage_override() {
        let mut style = CssStyle::browser_default();
        style.apply_dimensions("height", "50%");
        style.apply_dimensions("height", "invalid");
        assert_eq!(
            style.taffy_box_overrides.block_size[0],
            Some(CssLength::Percent(0.5))
        );

        style.apply_dimensions("min-height", "25%");
        style.apply_dimensions("min-height", "invalid");
        assert_eq!(
            style.taffy_box_overrides.block_size[1],
            Some(CssLength::Percent(0.25))
        );

        style.apply_dimensions("max-height", "75%");
        style.apply_dimensions("max-height", "invalid");
        assert_eq!(
            style.taffy_box_overrides.block_size[2],
            Some(CssLength::Percent(0.75))
        );
    }

    #[test]
    fn unresolved_maximum_percentage_replaces_an_earlier_px_maximum() {
        let mut style = CssStyle::browser_default();
        style.apply_dimensions("max-height", "40px");
        style.apply_dimensions("max-height", "50%");

        assert_eq!(style.max_height, None);
        assert_eq!(
            style.taffy_box_overrides.block_size[2],
            Some(CssLength::Percent(0.5))
        );
    }
}
