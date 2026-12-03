use super::super::{CssBorderStyle, CssStyle, normalized_property_name};

type BorderSideValues<'a> = (Option<f32>, Option<CssBorderStyle>, &'a Option<String>);

impl CssStyle {
    pub(in super::super) fn apply_inherited_border_declaration(
        &mut self,
        name: &str,
        value: &str,
        inherited: &Self,
    ) -> bool {
        if !value.trim().eq_ignore_ascii_case("inherit") {
            return false;
        }
        match normalized_property_name(name).as_ref() {
            "border" => self.inherit_border(inherited),
            "border-top" => self.inherit_border_side("top", inherited),
            "border-right" => self.inherit_border_side("right", inherited),
            "border-bottom" => self.inherit_border_side("bottom", inherited),
            "border-left" => self.inherit_border_side("left", inherited),
            _ => return false,
        }
        true
    }

    fn inherit_border(&mut self, inherited: &Self) {
        self.border = inherited.border.clone();
        self.border_style = inherited.border_style;
        self.border_width = inherited.border_width;
        self.border_top_style = inherited.border_top_style;
        self.border_right_style = inherited.border_right_style;
        self.border_bottom_style = inherited.border_bottom_style;
        self.border_left_style = inherited.border_left_style;
        self.border_top_width = inherited.border_top_width;
        self.border_right_width = inherited.border_right_width;
        self.border_bottom_width = inherited.border_bottom_width;
        self.border_left_width = inherited.border_left_width;
        self.border_top_color = inherited.border_top_color.clone();
        self.border_right_color = inherited.border_right_color.clone();
        self.border_bottom_color = inherited.border_bottom_color.clone();
        self.border_left_color = inherited.border_left_color.clone();
        self.explicit_border = true;
        self.border_shorthand_explicit = true;
        self.border_style_explicit = false;
        self.border_width_explicit = false;
    }

    fn inherit_border_side(&mut self, side: &str, inherited: &Self) {
        let Some((width, style, color)) = inherited.computed_border_side(side) else {
            return;
        };
        self.set_border_side_width(side, width);
        self.set_border_side_style(side, style);
        self.set_border_side_color(side, color);
        self.explicit_border = true;
    }

    fn computed_border_side(&self, side: &str) -> Option<(f32, CssBorderStyle, String)> {
        let (width, style, color) = self.border_side_values(side)?;
        let color = match color.clone().or_else(|| self.border.clone()) {
            Some(color) => color,
            None => self.color.clone(),
        };
        Some((
            width.unwrap_or(self.border_width),
            style.unwrap_or(self.border_style),
            color,
        ))
    }

    fn border_side_values(&self, side: &str) -> Option<BorderSideValues<'_>> {
        match side {
            "top" => Some((
                self.border_top_width,
                self.border_top_style,
                &self.border_top_color,
            )),
            "right" => Some((
                self.border_right_width,
                self.border_right_style,
                &self.border_right_color,
            )),
            "bottom" => Some((
                self.border_bottom_width,
                self.border_bottom_style,
                &self.border_bottom_color,
            )),
            "left" => Some((
                self.border_left_width,
                self.border_left_style,
                &self.border_left_color,
            )),
            _ => None,
        }
    }
}
