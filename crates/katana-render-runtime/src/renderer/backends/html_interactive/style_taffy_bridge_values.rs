use super::value::{expand_box_values, split_top_level_whitespace};
use super::{BOX_EDGE_COUNT, CssLength, CssStyle, CssTaffyLengthAuto};

impl CssStyle {
    pub(super) fn bridge_box_sides(
        &self,
        value: &str,
        signed: bool,
    ) -> Option<[CssLength; BOX_EDGE_COUNT]> {
        let values = split_top_level_whitespace(value)
            .into_iter()
            .map(|value| self.bridge_box_length(value, signed))
            .collect::<Option<Vec<_>>>()?;
        expand_box_values(&values)
    }

    pub(super) fn bridge_margin_sides(
        &self,
        value: &str,
    ) -> Option<[CssTaffyLengthAuto; BOX_EDGE_COUNT]> {
        let values = split_top_level_whitespace(value)
            .into_iter()
            .map(|value| self.bridge_margin_value(value))
            .collect::<Option<Vec<_>>>()?;
        expand_box_values(&values)
    }

    pub(super) fn bridge_box_length(&self, value: &str, signed: bool) -> Option<CssLength> {
        if let Some(percent) = value.trim().strip_suffix('%') {
            let percent = percent.trim().parse::<f32>().ok()? / 100.0;
            return (percent.is_finite() && (signed || percent >= 0.0))
                .then_some(CssLength::Percent(percent));
        }
        self.box_length(value, signed).map(CssLength::Px)
    }

    pub(super) fn bridge_margin_value(&self, value: &str) -> Option<CssTaffyLengthAuto> {
        if value.trim().eq_ignore_ascii_case("auto") {
            Some(CssTaffyLengthAuto::Auto)
        } else {
            self.bridge_box_length(value, true)
                .map(CssTaffyLengthAuto::Length)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{CssLength, CssStyle, CssTaffyLengthAuto};

    #[test]
    fn bridge_margin_preserves_auto_and_signed_lengths() {
        let style = CssStyle::browser_default();
        assert_eq!(
            style.bridge_margin_value("AUTO"),
            Some(CssTaffyLengthAuto::Auto)
        );
        assert_eq!(
            style.bridge_margin_value("-25%"),
            Some(CssTaffyLengthAuto::Length(CssLength::Percent(-0.25)))
        );
        assert_eq!(
            style.bridge_margin_value("-2px"),
            Some(CssTaffyLengthAuto::Length(CssLength::Px(-2.0)))
        );
        assert_eq!(style.bridge_margin_value("bad"), None);
    }
}
