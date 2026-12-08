use super::{CssPosition, CssStyle};

impl CssStyle {
    pub(in super::super) fn has_plain_static_box(&self) -> bool {
        self.background.is_none()
            && self.box_shadow.is_none()
            && self.border_width == 0.0
            && self.border_top_width.is_none()
            && self.border_right_width.is_none()
            && self.border_bottom_width.is_none()
            && self.border_left_width.is_none()
            && self.padding_top == 0.0
            && self.padding_right == 0.0
            && self.padding_bottom == 0.0
            && self.padding_left == 0.0
            && self.position == CssPosition::Static
    }
}
