use super::{CssLength, CssStyle, CssTaffyLengthAuto};

impl CssStyle {
    pub(in crate::renderer::backends::html_interactive) fn resolve_margin_against_inline_size(
        &mut self,
        inline_size: f32,
    ) {
        let [top, right, bottom, left] = self.taffy_box_overrides.margin;
        if [top, right, bottom, left].iter().all(Option::is_none) {
            return;
        }
        self.margin_top = resolved_margin(top, self.margin_top, inline_size);
        self.margin_right = resolved_margin(right, self.margin_right, inline_size);
        self.margin_bottom = resolved_margin(bottom, self.margin_bottom, inline_size);
        self.margin_left = resolved_margin(left, self.margin_left, inline_size);
    }
}

fn resolved_margin(value: Option<CssTaffyLengthAuto>, fallback: f32, inline_size: f32) -> f32 {
    match value {
        Some(CssTaffyLengthAuto::Length(CssLength::Px(value))) => value,
        Some(CssTaffyLengthAuto::Length(CssLength::Percent(value))) => inline_size * value,
        Some(CssTaffyLengthAuto::Auto) | None => fallback,
    }
}

#[cfg(test)]
mod tests {
    use super::{CssLength, CssTaffyLengthAuto, resolved_margin};

    #[test]
    fn margin_overrides_resolve_pixels_percent_and_auto() {
        assert_eq!(
            resolved_margin(
                Some(CssTaffyLengthAuto::Length(CssLength::Px(8.0))),
                3.0,
                200.0
            ),
            8.0
        );
        assert_eq!(
            resolved_margin(
                Some(CssTaffyLengthAuto::Length(CssLength::Percent(0.1))),
                3.0,
                200.0
            ),
            20.0
        );
        assert_eq!(
            resolved_margin(Some(CssTaffyLengthAuto::Auto), 3.0, 200.0),
            3.0
        );
    }
}
