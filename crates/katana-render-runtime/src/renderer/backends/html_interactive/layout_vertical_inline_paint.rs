use super::super::layout::HtmlLayoutRenderer;
use super::super::style::{CssPosition, CssWritingMode};
use super::{ColumnItem, CssStyle, InlineEvent, VerticalInlinePlan};

#[cfg(test)]
#[path = "layout_vertical_inline_paint_tests.rs"]
mod tests;

impl VerticalInlinePlan {
    pub(in crate::renderer::backends::html_interactive) fn paint(
        &self,
        renderer: &mut HtmlLayoutRenderer,
        origin: (f32, f32),
        width: f32,
        mode: CssWritingMode,
    ) {
        let mut owners = Vec::new();
        for event in &self.events {
            match event {
                InlineEvent::Enter(node_id) => {
                    owners.push(enter_fragment(renderer, *node_id));
                }
                InlineEvent::Leave(node_id) => {
                    leave_fragment(renderer, *node_id, owners.pop(), origin);
                }
                InlineEvent::Text {
                    text,
                    style,
                    item,
                    sideways,
                } => {
                    let center = origin.0 + self.columns.column_center(*item, width, mode);
                    let top = origin.1 + item.inline_start;
                    paint_fragment(renderer, text, (center, top), style, *item, *sideways);
                }
            }
        }
    }
}

fn enter_fragment(renderer: &mut HtmlLayoutRenderer, node_id: u64) -> usize {
    renderer.ownership.inline_fragment_owners.push(node_id);
    renderer.start_element_box(
        node_id,
        renderer.in_flow_positioning_context(),
        true,
        renderer.positioning_origin_node_id(node_id, CssPosition::Static),
    )
}

fn leave_fragment(
    renderer: &mut HtmlLayoutRenderer,
    node_id: u64,
    index: Option<usize>,
    origin: (f32, f32),
) {
    let owner = renderer.ownership.inline_fragment_owners.pop();
    debug_assert_eq!(owner, Some(node_id));
    if let Some(index) = index {
        renderer.finish_inline_fragment_box(index, node_id, origin.0, origin.1);
    }
}

fn paint_fragment(
    renderer: &mut HtmlLayoutRenderer,
    text: &str,
    origin: (f32, f32),
    style: &CssStyle,
    item: ColumnItem,
    sideways: bool,
) {
    let (center, top) = origin;
    renderer.record_inline_fragment(
        center - style.line_height / 2.0,
        top,
        style.line_height,
        item.inline_size,
    );
    renderer.paint_vertical_text(text, center, top, style, sideways);
}
