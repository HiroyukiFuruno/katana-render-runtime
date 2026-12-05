use super::super::{BoxSide, CssStyle};

impl CssStyle {
    pub(crate) fn apply_padding_property(&mut self, name: &str, value: &str) {
        let applied = match name {
            "padding" => self.apply_padding(value),
            "padding-top" => self.apply_padding_side(BoxSide::Top, value),
            "padding-right" => self.apply_padding_side(BoxSide::Right, value),
            "padding-bottom" => self.apply_padding_side(BoxSide::Bottom, value),
            "padding-left" => self.apply_padding_side(BoxSide::Left, value),
            _ => false,
        };
        if applied {
            self.explicit_padding = true;
            self.record_explicit_horizontal_padding(name);
        }
    }

    fn record_explicit_horizontal_padding(&mut self, name: &str) {
        if name == "padding" || name == "padding-left" {
            self.explicit_padding_left = true;
        }
    }
}
