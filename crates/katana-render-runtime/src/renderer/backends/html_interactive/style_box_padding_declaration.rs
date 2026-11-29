use super::super::CssStyle;

const TOP: usize = 0;
const RIGHT: usize = 1;
const BOTTOM: usize = 2;
const LEFT: usize = 3;

impl CssStyle {
    pub(crate) fn apply_padding_property(&mut self, name: &str, value: &str) {
        let applied = match name {
            "padding" => self.apply_padding(value),
            "padding-top" => self.apply_padding_side(TOP, value),
            "padding-right" => self.apply_padding_side(RIGHT, value),
            "padding-bottom" => self.apply_padding_side(BOTTOM, value),
            "padding-left" => self.apply_padding_side(LEFT, value),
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
