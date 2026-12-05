use super::{BOX_EDGE_COUNT, CssLength, CssStyle};

const TOP: usize = 0;
const RIGHT: usize = 1;
const BOTTOM: usize = 2;
const LEFT: usize = 3;

impl CssStyle {
    pub(in crate::renderer::backends::html_interactive) fn resolve_padding_against_inline_size(
        &mut self,
        inline_size: f32,
    ) {
        let [top, right, bottom, left] = self.taffy_box_overrides.padding;
        if [top, right, bottom, left].iter().all(Option::is_none) {
            return;
        }
        self.padding_top = resolved_padding(top, self.padding_top, inline_size);
        self.padding_right = resolved_padding(right, self.padding_right, inline_size);
        self.padding_bottom = resolved_padding(bottom, self.padding_bottom, inline_size);
        self.padding_left = resolved_padding(left, self.padding_left, inline_size);
    }

    pub(in crate::renderer::backends::html_interactive) fn apply_resolved_padding(
        &mut self,
        padding: [f32; BOX_EDGE_COUNT],
    ) {
        let [top, right, bottom, left] = self.taffy_box_overrides.padding;
        if top.is_some() {
            self.padding_top = padding[TOP];
        }
        if right.is_some() {
            self.padding_right = padding[RIGHT];
        }
        if bottom.is_some() {
            self.padding_bottom = padding[BOTTOM];
        }
        if left.is_some() {
            self.padding_left = padding[LEFT];
        }
    }
}

fn resolved_padding(value: Option<CssLength>, fallback: f32, inline_size: f32) -> f32 {
    match value {
        Some(CssLength::Px(value)) => value,
        Some(CssLength::Percent(value)) => inline_size * value,
        None => fallback,
    }
}

#[cfg(test)]
mod tests {
    use super::{CssLength, resolved_padding};

    #[test]
    fn padding_overrides_resolve_pixels_percent_and_fallback() {
        assert_eq!(resolved_padding(Some(CssLength::Px(8.0)), 3.0, 200.0), 8.0);
        assert_eq!(
            resolved_padding(Some(CssLength::Percent(0.1)), 3.0, 200.0),
            20.0
        );
        assert_eq!(resolved_padding(None, 3.0, 200.0), 3.0);
    }
}
