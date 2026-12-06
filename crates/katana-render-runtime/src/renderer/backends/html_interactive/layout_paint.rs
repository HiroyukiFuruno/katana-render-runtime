use super::layout::HtmlLayoutRenderer;
#[path = "layout_paint_text.rs"]
pub(super) mod paint_text;
use super::style::CssStyle;
use super::svg::box_svg;

impl HtmlLayoutRenderer {
    pub(super) fn paint_box(&mut self, x: f32, y: f32, width: f32, height: f32, style: &CssStyle) {
        let gradient_id = self.next_gradient_id;
        self.next_gradient_id += 1;
        self.svg.push_str(&box_svg(
            gradient_id,
            x - self.scroll_x,
            y - self.scroll_y,
            width,
            height,
            style,
        ));
        self.paint_outline(x, y, width, height, style);
    }

    pub(super) fn insert_box(
        &mut self,
        index: usize,
        x: f32,
        y: f32,
        width: f32,
        height: f32,
        style: &CssStyle,
    ) {
        let gradient_id = self.next_gradient_id;
        self.next_gradient_id += 1;
        let mut markup = box_svg(
            gradient_id,
            x - self.scroll_x,
            y - self.scroll_y,
            width,
            height,
            style,
        );
        markup.push_str(&self.outline_markup(x, y, width, height, style));
        self.svg.insert_str(index, &markup);
    }

    pub(super) fn paint_outline(
        &mut self,
        x: f32,
        y: f32,
        width: f32,
        height: f32,
        style: &CssStyle,
    ) {
        let markup = self.outline_markup(x, y, width, height, style);
        self.svg.push_str(&markup);
    }

    fn outline_markup(&self, x: f32, y: f32, width: f32, height: f32, style: &CssStyle) -> String {
        let Some(outline) = &style.outline else {
            return String::new();
        };
        if outline.width <= 0.0 || outline.style == super::style::CssBorderStyle::None {
            return String::new();
        }
        let half = outline.width / 2.0;
        let x = x - self.scroll_x - half;
        let y = y - self.scroll_y - half;
        let width = width + outline.width;
        let height = height + outline.width;
        let color = super::svg::escape_xml(outline.color.as_deref().unwrap_or(&style.color));
        let dash = match outline.style {
            super::style::CssBorderStyle::Dashed => format!(
                " stroke-dasharray=\"{} {}\"",
                outline.width * 3.0,
                outline.width * 3.0
            ),
            super::style::CssBorderStyle::Dotted => {
                format!(" stroke-dasharray=\"{} {}\"", outline.width, outline.width)
            }
            _ => String::new(),
        };
        format!(
            "<rect x=\"{x}\" y=\"{y}\" width=\"{width}\" height=\"{height}\" fill=\"none\" stroke=\"{color}\" stroke-width=\"{}\"{dash}/>",
            outline.width
        )
    }
}
