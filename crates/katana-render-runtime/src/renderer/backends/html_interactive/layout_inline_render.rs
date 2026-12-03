use super::super::super::html_document::HtmlDocumentNode;
use super::super::document::wrap_text_with_initial_width;
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::{CssPosition, CssStyle};
use super::super::types::DetailsContext;
use super::InlineMeasurement;
use super::floats::InlineFloat;
use super::following::{InlineFollowing, visible_inline_indices};
#[path = "layout_inline_margin.rs"]
mod margin;
#[path = "layout_inline_whitespace.rs"]
pub(super) mod whitespace;
use super::state::InlineFlowState;
use super::{advance_inline_text, inline_flow_fragment};
use whitespace::normalized_inline_text;

impl HtmlLayoutRenderer {
    fn render_inline_or_block_node(
        &mut self,
        nodes: &[HtmlDocumentNode],
        index: usize,
        inherited: &CssStyle,
        details: DetailsContext,
        inline: &mut InlineFlowState,
        outer: Option<&InlineFollowing<'_>>,
    ) {
        let node = &nodes[index];
        if skip_inline_node(node, inherited, inline) {
            return;
        }
        if matches!(node, HtmlDocumentNode::Element { tag, .. } if tag == "br") {
            self.render_inline_break(inherited.line_height, inline);
            return;
        }
        if self.render_inline_float(node, inherited, details, inline) {
            return;
        }
        if !inline.has_items {
            inline.cursor_x =
                InlineMeasurement::run_start_x(&nodes[index..], inline.x, inline.width, inherited);
        }
        let following = InlineFollowing::after(nodes, index, inherited, outer);
        self.render_inline_node_content(node, inherited, details, inline, &following);
    }

    fn render_inline_node_content(
        &mut self,
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        details: DetailsContext,
        inline: &mut InlineFlowState,
        following: &InlineFollowing<'_>,
    ) {
        if let HtmlDocumentNode::Text(text) = node {
            let style =
                following.style_for_text(text, inherited, &self.clickable_nodes, inline.width);
            self.render_inline_text(text, &style, inline);
        } else if let Some(fragment) =
            inline_flow_fragment(node, inherited, &self.clickable_nodes, inline.width)
        {
            self.render_inline_flow_children(&fragment, details, inline, following);
        } else if let Some(width) = InlineMeasurement::node_width(node, inherited, inline.width) {
            self.render_inline_node(node, width, inline.width, inherited, details, inline);
        } else {
            self.render_block_node(node, inherited, details, inline);
        }
    }

    fn render_inline_break(&mut self, line_height: f32, inline: &mut InlineFlowState) {
        self.record_inline_fragment(inline.cursor_x, inline.y, 0.0, line_height);
        inline.y = inline.bottom.max(inline.y + line_height);
        inline.cursor_x = inline.x;
        inline.bottom = inline.y;
        inline.has_items = false;
        inline.pending_space_width = None;
    }

    fn render_inline_float(
        &mut self,
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        details: DetailsContext,
        inline: &mut InlineFlowState,
    ) -> bool {
        let Some((side, float_width)) = InlineFloat::node_geometry(node, inherited, inline.width)
        else {
            return false;
        };
        let float_y =
            InlineFloat::clearance_y(node, inherited, inline).map_or(inline.y, |y| inline.y.max(y));
        let bottom = self.render_floated_node(
            node,
            side,
            super::super::types::LayoutContext::new(
                inline.x,
                float_y,
                float_width,
                inherited,
                details,
            ),
            inline.width,
        );
        inline.remember_float(side, bottom);
        true
    }

    fn render_inline_flow_children(
        &mut self,
        fragment: &super::fragment::InlineFragment<'_>,
        details: DetailsContext,
        inline: &mut InlineFlowState,
        following: &InlineFollowing<'_>,
    ) {
        let node_id = fragment.node_id;
        let element_box_index = self.start_element_box(
            node_id,
            self.in_flow_positioning_context(),
            true,
            self.positioning_origin_node_id(node_id, CssPosition::Static),
        );
        let (insertion_x, insertion_y) = (inline.cursor_x, inline.y);
        self.ownership.inline_fragment_owners.push(node_id);
        for index in visible_inline_indices(fragment.children) {
            self.render_inline_or_block_node(
                fragment.children,
                index,
                &fragment.style,
                details,
                inline,
                Some(following),
            );
        }
        let popped_owner = self.ownership.inline_fragment_owners.pop();
        debug_assert_eq!(popped_owner, Some(node_id));
        self.finish_inline_fragment_box(element_box_index, node_id, insertion_x, insertion_y);
    }

    fn render_inline_text(&mut self, text: &str, style: &CssStyle, inline: &mut InlineFlowState) {
        let normalized = normalized_inline_text(text, inline, style);
        let text = normalized.as_str();
        let initial_x = inline.cursor_x;
        let initial_y = inline.y;
        let remaining_width =
            (inline.x + inline.width - initial_x).max(super::super::constants::MIN_LAYOUT_WIDTH);
        let lines = wrap_text_with_initial_width(text, remaining_width, inline.width, style);
        self.paint_inline_lines(&lines, initial_x, initial_y, style, inline);
        advance_inline_text(inline, text, &lines, remaining_width, initial_y, style);
        inline.has_items = true;
    }

    pub(super) fn render_block_node(
        &mut self,
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        details: DetailsContext,
        inline: &mut InlineFlowState,
    ) {
        if inline.has_items {
            inline.y = inline.bottom;
            inline.cursor_x = inline.x;
            inline.has_items = false;
        }
        if let Some(y) = InlineFloat::clearance_y(node, inherited, inline) {
            inline.y = inline.y.max(y);
            inline.bottom = inline.bottom.max(inline.y);
        }
        inline.pending_space_width = None;
        inline.y = self.render_node(node, inline.x, inline.y, inline.width, inherited, details);
    }
}

fn skip_inline_node(
    node: &HtmlDocumentNode,
    style: &CssStyle,
    inline: &mut InlineFlowState,
) -> bool {
    if matches!(node, HtmlDocumentNode::Text(text) if text.chars().all(super::super::layout_text::is_css_whitespace))
    {
        whitespace::remember_pending_inline_space(inline, style);
        return true;
    }
    false
}
