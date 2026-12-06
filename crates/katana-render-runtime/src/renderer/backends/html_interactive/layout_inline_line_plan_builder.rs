use super::super::following::{InlineFollowing, is_hidden_inline_node};
use super::super::render::whitespace::normalized_inline_text;
use super::super::{InlineFlowState, InlineMeasurement};
use super::{CssStyle, HashSet, HtmlDocumentNode, InlineLineMetrics};
#[path = "layout_inline_line_plan_link.rs"]
mod link;
use link::plain_link_width;

pub(super) struct LinePlanBuilder {
    pub(super) completed_metrics: Vec<InlineLineMetrics>,
    current_metrics: InlineLineMetrics,
    flow: InlineFlowState,
    inherited: CssStyle,
    pub(super) text_runs: usize,
    pub(super) has_atomic_or_block: bool,
    pub(super) line_widths: Vec<f32>,
}

impl LinePlanBuilder {
    pub(super) fn new(inherited: &CssStyle, width: f32) -> Self {
        Self {
            completed_metrics: Vec::with_capacity(1),
            current_metrics: InlineLineMetrics::default(),
            flow: InlineFlowState::new(0.0, 0.0, width),
            inherited: inherited.clone(),
            text_runs: 0,
            has_atomic_or_block: false,
            line_widths: Vec::new(),
        }
    }

    pub(super) fn finish_line(&mut self) {
        self.line_widths.push(self.flow.cursor_x);
        self.completed_metrics
            .push(std::mem::take(&mut self.current_metrics));
    }

    pub(super) fn add_nodes(
        &mut self,
        nodes: &[HtmlDocumentNode],
        inherited: &CssStyle,
        clickable: &HashSet<u64>,
        outer: Option<&InlineFollowing<'_>>,
    ) {
        for (index, node) in nodes.iter().enumerate() {
            let following = InlineFollowing::after(nodes, index, inherited, outer);
            if self.finish_at_break(node) || !self.add_node(node, inherited, clickable, &following)
            {
                break;
            }
        }
    }

    fn finish_at_break(&mut self, node: &HtmlDocumentNode) -> bool {
        if !is_hidden_inline_node(node)
            && matches!(node, HtmlDocumentNode::Element { tag, .. } if tag == "br")
        {
            self.finish_line();
            return true;
        }
        false
    }

    fn add_node(
        &mut self,
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        clickable: &HashSet<u64>,
        following: &InlineFollowing<'_>,
    ) -> bool {
        if is_hidden_inline_node(node) {
            return true;
        }
        if let HtmlDocumentNode::Text(text) = node {
            let style = following.style_for_text(text, inherited, clickable, self.flow.width);
            self.add_text(text, &style, following, clickable);
            return true;
        }
        let Some(fragment) =
            super::super::inline_flow_fragment(node, inherited, clickable, self.flow.width)
        else {
            return self.add_atomic(node, inherited);
        };
        self.add_nodes(
            fragment.children,
            &fragment.style,
            clickable,
            Some(following),
        );
        true
    }

    fn add_atomic(&mut self, node: &HtmlDocumentNode, inherited: &CssStyle) -> bool {
        super::super::render::whitespace::advance_pending_inline_space(&mut self.flow, inherited);
        if let Some(width) = plain_link_width(node, inherited, self.flow.width) {
            self.add_plain_link(width, inherited);
            return true;
        }
        self.has_atomic_or_block = true;
        let Some(atomic) =
            super::super::atomic_metrics::inline_flex_metrics(node, inherited, self.flow.width)
        else {
            return false;
        };
        if self.flow.has_items && self.flow.cursor_x + atomic.width > self.flow.width {
            self.finish_line();
            self.flow.cursor_x = 0.0;
        }
        self.current_metrics.add_text("strut", &self.inherited);
        self.current_metrics.add_box(atomic.baseline, atomic.height);
        self.flow.cursor_x += atomic.width;
        self.flow.has_items = true;
        true
    }

    fn add_plain_link(&mut self, width: f32, inherited: &CssStyle) {
        if self.flow.has_items && self.flow.cursor_x + width > self.flow.width {
            self.finish_line();
            self.flow.cursor_x = 0.0;
        }
        self.current_metrics.add_strut(inherited);
        self.flow.cursor_x += width;
        self.flow.has_items = true;
        self.text_runs += 1;
    }

    fn add_text(
        &mut self,
        text: &str,
        style: &CssStyle,
        following: &InlineFollowing<'_>,
        clickable: &HashSet<u64>,
    ) {
        let text = normalized_inline_text(text, &mut self.flow, style);
        if text.is_empty() {
            return;
        }
        self.text_runs += 1;
        let remaining = (self.flow.width - self.flow.cursor_x)
            .max(super::super::super::constants::MIN_LAYOUT_WIDTH);
        let lines = following.wrapped_text(&text, remaining, self.flow.width, style, clickable);
        for (index, line) in lines.iter().enumerate() {
            if index != 0 {
                self.finish_line();
                self.flow.cursor_x = 0.0;
            }
            self.flow.cursor_x += InlineMeasurement::text_width(&line.text, style);
            if needs_parent_strut(style, &self.inherited) {
                self.current_metrics.add_strut(&self.inherited);
            }
            self.current_metrics.add_text(&line.text, style);
        }
        self.flow.has_items = true;
    }
}

fn needs_parent_strut(style: &CssStyle, inherited: &CssStyle) -> bool {
    style.font_size < inherited.font_size
        || style.used_font_family() != inherited.used_font_family()
}
