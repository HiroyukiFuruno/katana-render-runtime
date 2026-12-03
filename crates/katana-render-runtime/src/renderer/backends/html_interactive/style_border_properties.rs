use super::super::super::document::{css_value_components, single_border_color};
use super::super::types::CssBorderStyle;
use super::CssStyle;
use super::border_values::{BorderComponents, border_components, border_style, border_styles};

const BORDER_EDGE_COUNT: usize = 4;

impl CssStyle {
    pub(in crate::renderer::backends::html_interactive) fn apply_border(&mut self, value: &str) {
        let Some(components) = border_components(value) else {
            return;
        };
        self.begin_border_shorthand();
        match components {
            BorderComponents::Values { .. } if value.trim().eq_ignore_ascii_case("none") => {
                self.reset_border_none()
            }
            BorderComponents::Values {
                color,
                style,
                width,
            } => self.apply_border_components(color, style, width),
        }
    }

    fn begin_border_shorthand(&mut self) {
        self.explicit_border = true;
        self.border_shorthand_explicit = true;
        self.border_style_explicit = false;
        self.border_width_explicit = false;
        self.clear_border_edge_overrides();
    }

    fn reset_border_none(&mut self) {
        self.border = None;
        self.border_style = CssBorderStyle::None;
        self.border_width = 0.0;
    }

    fn apply_border_components(
        &mut self,
        color: Option<String>,
        style: Option<CssBorderStyle>,
        width: Option<f32>,
    ) {
        self.border_style = style.unwrap_or(CssBorderStyle::None);
        self.clear_border_edge_styles();
        self.border = color.or_else(|| self.border.clone());
        self.border_width = width.unwrap_or_else(|| {
            if self.border.is_some() {
                1.0
            } else {
                self.border_width
            }
        });
    }

    pub(in crate::renderer::backends::html_interactive) fn apply_border_style(
        &mut self,
        value: &str,
    ) {
        let Some([top, right, bottom, left]) = border_styles(value) else {
            return;
        };
        self.explicit_border = true;
        self.border_style_explicit = true;
        self.border_style = top;
        self.border_top_style = Some(top);
        self.border_right_style = (right != top).then_some(right);
        self.border_bottom_style = (bottom != top).then_some(bottom);
        self.border_left_style = (left != top).then_some(left);
    }

    pub(in crate::renderer::backends::html_interactive) fn apply_border_color(
        &mut self,
        value: &str,
    ) {
        let Some([top, right, bottom, left]) = border_colors(value) else {
            return;
        };
        self.explicit_border = true;
        self.border = Some(top.clone());
        self.border_top_color = None;
        self.border_right_color = (right != top).then_some(right);
        self.border_bottom_color = (bottom != top).then_some(bottom);
        self.border_left_color = (left != top).then_some(left);
    }

    pub(in crate::renderer::backends::html_interactive) fn apply_border_side(
        &mut self,
        name: &str,
        value: &str,
    ) {
        let side = name
            .to_ascii_lowercase()
            .strip_prefix("border-")
            .map(str::to_string);
        let Some(side) = side else {
            return;
        };
        let Some(components) = border_components(value) else {
            return;
        };
        self.explicit_border = true;
        self.apply_border_side_components(&side, components);
    }

    fn apply_border_side_components(&mut self, side: &str, components: BorderComponents) {
        let BorderComponents::Values {
            color,
            style,
            width,
        } = components;
        let current_width = self.border_side_width(side);
        let width = width.unwrap_or_else(|| if color.is_some() { 1.0 } else { current_width });
        self.set_border_side_width(side, width);
        self.set_border_side_style(side, style.unwrap_or(CssBorderStyle::None));
        if let Some(color) = color {
            self.set_border_side_color(side, color);
        }
    }

    pub(in crate::renderer::backends::html_interactive) fn apply_border_side_style(
        &mut self,
        name: &str,
        value: &str,
    ) {
        let Some(style) = border_style(value) else {
            return;
        };
        let Some(side) = name
            .to_ascii_lowercase()
            .strip_prefix("border-")
            .and_then(|value| value.strip_suffix("-style"))
            .map(str::to_string)
        else {
            return;
        };
        self.explicit_border = true;
        self.set_border_side_style(&side, style);
    }

    pub(in crate::renderer::backends::html_interactive) fn apply_border_side_color(
        &mut self,
        name: &str,
        value: &str,
    ) {
        let Some(color) = single_border_color(value) else {
            return;
        };
        let lower_name = name.to_ascii_lowercase();
        let side = lower_name
            .strip_prefix("border-")
            .and_then(|value| value.strip_suffix("-color"));
        if let Some(side) = side {
            self.explicit_border = true;
            self.set_border_side_color(side, color);
        }
    }

    fn clear_border_edge_overrides(&mut self) {
        self.border_top_width = None;
        self.border_right_width = None;
        self.border_bottom_width = None;
        self.border_left_width = None;
        self.border_top_color = None;
        self.border_right_color = None;
        self.border_bottom_color = None;
        self.border_left_color = None;
        self.clear_border_edge_styles();
    }

    fn clear_border_edge_styles(&mut self) {
        self.border_top_style = None;
        self.border_right_style = None;
        self.border_bottom_style = None;
        self.border_left_style = None;
    }
}

fn border_colors(value: &str) -> Option<[String; BORDER_EDGE_COUNT]> {
    let colors = css_value_components(value)
        .into_iter()
        .map(single_border_color)
        .collect::<Option<Vec<_>>>()?;
    match colors.as_slice() {
        [one] => Some([one.clone(), one.clone(), one.clone(), one.clone()]),
        [top, right] => Some([top.clone(), right.clone(), top.clone(), right.clone()]),
        [top, right, bottom] => Some([top.clone(), right.clone(), bottom.clone(), right.clone()]),
        [top, right, bottom, left] => {
            Some([top.clone(), right.clone(), bottom.clone(), left.clone()])
        }
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn border_color_shorthand_expands_two_and_three_sides() {
        let two = super::border_colors("red blue");
        let three = super::border_colors("red blue green");
        assert_eq!(
            two,
            Some(["red", "blue", "red", "blue"].map(str::to_string))
        );
        assert_eq!(
            three,
            Some(["red", "blue", "green", "blue"].map(str::to_string))
        );
    }
    use super::super::CssStyle;
    use crate::renderer::backends::html_interactive::style::CssBorderStyle;

    #[test]
    fn invalid_border_shorthands_preserve_existing_state() {
        let mut style = CssStyle::browser_default();
        style.apply_border_style("solid dashed dotted none");
        style.border_width = 3.0;

        for invalid in ["unsupported", "solid dashed dotted none hidden"] {
            style.apply_border_style(invalid);
            assert_eq!(style.border_style, CssBorderStyle::Solid);
            assert_eq!(style.border_width, 3.0);
            assert_eq!(style.border_right_style, Some(CssBorderStyle::Dashed));
            assert_eq!(style.border_bottom_style, Some(CssBorderStyle::Dotted));
            assert_eq!(style.border_left_style, Some(CssBorderStyle::None));
        }
    }

    #[test]
    fn invalid_border_side_names_do_not_change_edges() {
        let mut style = CssStyle::browser_default();
        style.apply_border_side("border-diagonal", "4px solid red");
        style.apply_border_side_style("border-diagonal-style", "dashed");
        style.apply_border_side_color("border-diagonal-color", "red");

        assert!(style.border_top_width.is_none());
        assert!(style.border_right_width.is_none());
        assert!(style.border_bottom_width.is_none());
        assert!(style.border_left_width.is_none());
    }

    #[test]
    fn invalid_border_side_style_keeps_prior_edge_and_records_authored_border() {
        let mut style = CssStyle::browser_default();
        style.apply_border_side_style("border-top-style", "solid");
        style.apply_border_side_style("border-top-style", "unsupported");
        style.apply_border_side_style("border-top", "dashed");
        assert_eq!(style.border_top_style, Some(CssBorderStyle::Solid));
        assert!(style.explicit_border);
    }

    #[test]
    fn invalid_border_shorthand_does_not_partially_apply_known_tokens() {
        let mut style = CssStyle::browser_default();
        style.apply_border("3px solid #abcdef");
        style.apply_border("solid bogus");

        assert_eq!(style.border.as_deref(), Some("#abcdef"));
        assert_eq!(style.border_style, CssBorderStyle::Solid);
        assert_eq!(style.border_width, 3.0);
    }

    #[test]
    fn invalid_border_side_shorthand_preserves_the_existing_edge() {
        let mut style = CssStyle::browser_default();
        style.apply_border_side("border-top", "4px solid #abcdef");
        style.apply_border_side("border-top", "solid bogus");

        assert_eq!(style.border_top_width, Some(4.0));
        assert_eq!(style.border_top_style, Some(CssBorderStyle::Solid));
        assert_eq!(style.border_top_color.as_deref(), Some("#abcdef"));
    }

    #[test]
    fn invalid_border_style_and_color_longhands_preserve_prior_values() {
        let mut style = CssStyle::browser_default();
        style.apply_border_style("dashed");
        style.apply_border_color("red");
        style.apply_border_side_style("border-top-style", "dotted");
        style.apply_border_side_color("border-top-color", "blue");
        style.apply_border_style("solid bogus");
        style.apply_border_color("blue bogus");
        style.apply_border_side_style("border-top-style", "solid bogus");
        style.apply_border_side_color("border-top-color", "red bogus");

        assert_eq!(style.border_style, CssBorderStyle::Dashed);
        assert_eq!(style.border.as_deref(), Some("red"));
        assert_eq!(style.border_top_style, Some(CssBorderStyle::Dotted));
        assert_eq!(style.border_top_color.as_deref(), Some("blue"));
    }
}
