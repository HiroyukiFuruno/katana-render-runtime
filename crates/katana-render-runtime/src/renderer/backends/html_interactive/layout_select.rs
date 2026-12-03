use super::super::html_document::HtmlDocumentNode;
use super::constants::{
    DEFAULT_SELECT_WIDTH, SELECT_ARROW_WIDTH, SELECT_HEIGHT, SELECT_TEXT_PADDING,
};
use super::control_style::{apply_disabled_select_color, select_style, select_uses_native_arrow};
use super::document::{attribute, node_text};
use super::layout::HtmlLayoutRenderer;
use super::style::CssStyle;
use super::svg::escape_xml;
use super::text_metrics::text_width;
use super::types::{ElementRenderContext, HitTargetKind, LayoutContext};

const ZERO_LENGTH: f32 = 0.0;
const HORIZONTAL_SIDE_COUNT: f32 = 2.0;
const SELECT_ARROW_LEFT_INSET: f32 = 11.0;
const SELECT_ARROW_HEIGHT: f32 = 4.0;
const SELECT_ARROW_HALF_WIDTH: f32 = 4.0;
const SELECT_ARROW_TOP_ADJUSTMENT: f32 = 0.5;
const SELECT_ARROW_STROKE_WIDTH: f32 = 2.0;
const NATIVE_ARROW_AUTO_CONTENT_INSET: f32 = 2.0;
const NO_ARROW_AUTO_CONTENT_INSET: f32 = 4.0;

impl HtmlLayoutRenderer {
    pub(super) fn render_select(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
    ) -> f32 {
        let x = layout.x + layout.style.margin_left;
        let y = layout.y + layout.style.margin_top;
        let options = option_texts(element.children);
        let selected = selected_option_text(&options);
        let mut style = select_style(layout.style);
        let native_arrow = select_uses_native_arrow(layout.style);
        let disabled = attribute(element.attributes, "disabled").is_some();
        apply_disabled_select_color(&mut style, disabled);
        let width = select_width(&options, layout.width, &style, native_arrow);
        let height = select_height(&style, native_arrow);
        self.record_leaf_box_geometry(element.node_id, x, y, width, height);
        self.paint_box(x, y, width, height, &style);
        self.paint_select_value(&selected, (x, y), (width, height), &style, native_arrow);
        if !disabled {
            self.push_target(element.node_id, x, y, width, height, HitTargetKind::Click);
        }
        y + height + style.margin_bottom
    }

    fn paint_select_value(
        &mut self,
        selected: &str,
        (x, y): (f32, f32),
        (width, height): (f32, f32),
        style: &CssStyle,
        native_arrow: bool,
    ) {
        let content_x = x + style.border_left_width() + style.padding_left;
        let text_inset = select_text_inset(style, native_arrow);
        self.paint_control_text(
            selected,
            content_x + text_inset,
            (style.content_width(width)
                - select_arrow_width(native_arrow)
                - text_inset * HORIZONTAL_SIDE_COUNT)
                .max(ZERO_LENGTH),
            y,
            height,
            style,
        );
        if native_arrow {
            self.paint_select_arrow(x, y, width, height, &style.color);
        }
    }

    fn paint_select_arrow(&mut self, x: f32, y: f32, width: f32, height: f32, color: &str) {
        let arrow_x = x + width - SELECT_ARROW_LEFT_INSET - self.scroll_x;
        let arrow_y = y + (height - SELECT_ARROW_HEIGHT) / NATIVE_ARROW_AUTO_CONTENT_INSET
            - SELECT_ARROW_TOP_ADJUSTMENT
            - self.scroll_y;
        self.svg.push_str(&format!(
            r##"<path d="M {arrow_x} {arrow_y} l {SELECT_ARROW_HALF_WIDTH} {SELECT_ARROW_HEIGHT} l {SELECT_ARROW_HALF_WIDTH} -{SELECT_ARROW_HEIGHT}" fill="none" stroke="{}" stroke-width="{SELECT_ARROW_STROKE_WIDTH}"/>"##,
            escape_xml(color),
        ));
    }
}

fn select_arrow_width(native_arrow: bool) -> f32 {
    if native_arrow {
        SELECT_ARROW_WIDTH
    } else {
        ZERO_LENGTH
    }
}

fn select_text_inset(style: &CssStyle, native_arrow: bool) -> f32 {
    if native_arrow && !style.explicit_padding_left {
        SELECT_TEXT_PADDING
    } else {
        ZERO_LENGTH
    }
}

fn select_width(
    options: &[(String, bool)],
    available: f32,
    style: &CssStyle,
    native_arrow: bool,
) -> f32 {
    if let Some(width) = style.explicit_width(available) {
        return width;
    }
    let intrinsic = options
        .iter()
        .map(|(option, _)| text_width(option, style))
        .fold(0.0, f32::max)
        + select_arrow_width(native_arrow)
        + style.padding_left
        + style.padding_right
        + style.border_left_width()
        + style.border_right_width();
    if native_arrow {
        intrinsic.max(DEFAULT_SELECT_WIDTH)
    } else {
        intrinsic
    }
}

fn select_height(style: &CssStyle, native_arrow: bool) -> f32 {
    style
        .height
        .map(|height| style.outer_height(height))
        .unwrap_or_else(|| {
            let content_height = if native_arrow {
                SELECT_HEIGHT - NATIVE_ARROW_AUTO_CONTENT_INSET
            } else {
                SELECT_HEIGHT - NO_ARROW_AUTO_CONTENT_INSET
            };
            content_height
                + style.padding_top
                + style.padding_bottom
                + style.border_top_width()
                + style.border_bottom_width()
        })
        .max(style.minimum_outer_height())
}

fn option_texts(children: &[HtmlDocumentNode]) -> Vec<(String, bool)> {
    children.iter().flat_map(option_texts_node).collect()
}

fn option_texts_node(node: &HtmlDocumentNode) -> Vec<(String, bool)> {
    match node {
        HtmlDocumentNode::Element {
            tag,
            children,
            attributes,
            ..
        } if tag == "option" => vec![(
            node_text(children),
            attribute(attributes, "selected").is_some(),
        )],
        HtmlDocumentNode::Element { children, .. } => {
            children.iter().flat_map(option_texts_node).collect()
        }
        HtmlDocumentNode::Text(_) => Vec::new(),
    }
}

fn selected_option_text(options: &[(String, bool)]) -> String {
    match options
        .iter()
        .find(|(_, selected)| *selected)
        .or_else(|| options.first())
    {
        Some((text, _)) => text.clone(),
        None => String::new(),
    }
}

#[cfg(test)]
#[path = "layout_select_tests.rs"]
mod tests;
