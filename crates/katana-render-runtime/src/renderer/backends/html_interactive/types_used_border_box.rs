use super::UsedBorderBox;
use taffy::geometry::Rect;

impl UsedBorderBox {
    pub(in crate::renderer::backends::html_interactive) fn translated(
        mut self,
        x: f32,
        y: f32,
    ) -> Self {
        self.x += x;
        self.y += y;
        self.padding_x += x;
        self.padding_y += y;
        self.content_x += x;
        self.content_y += y;
        self
    }

    pub(in crate::renderer::backends::html_interactive) fn from_taffy_edges(
        x: f32,
        y: f32,
        width: f32,
        height: f32,
        padding: Rect<f32>,
        border: Rect<f32>,
        margin_bottom: f32,
    ) -> Self {
        let padding_x = x + border.left;
        let padding_y = y + border.top;
        let padding_width = (width - border.left - border.right).max(0.0);
        let padding_height = (height - border.top - border.bottom).max(0.0);
        Self {
            x,
            y,
            width,
            height,
            padding_x,
            padding_y,
            padding_width,
            padding_height,
            content_x: padding_x + padding.left,
            content_y: padding_y + padding.top,
            content_width: (padding_width - padding.left - padding.right).max(0.0),
            content_height: (padding_height - padding.top - padding.bottom).max(0.0),
            margin_bottom,
        }
    }
}
