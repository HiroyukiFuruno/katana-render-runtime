use super::super::super::super::html_document::HtmlDocumentNode;
use super::super::super::layout::HtmlLayoutRenderer;
use super::super::super::style::CssStyle;
use super::super::super::types::{DetailsContext, LayoutContext};
use super::super::following::visible_inline_indices;
use super::super::state::InlineFlowState;
#[path = "layout_inline_margin_state.rs"]
mod state;

#[cfg(test)]
use state::collapsed_margin;
use state::{block_margins, collapsed_margin_overlap, parent_allows_collapse};

struct MarginRenderContext<'a> {
    nodes: &'a [HtmlDocumentNode],
    index: usize,
    inherited: &'a CssStyle,
    details: DetailsContext,
    inline: &'a mut InlineFlowState,
    previous_block_bottom_margin: &'a mut f32,
    previous_block_collapsible: &'a mut bool,
}

impl HtmlLayoutRenderer {
    pub(crate) fn render_nodes(
        &mut self,
        nodes: &[HtmlDocumentNode],
        x: f32,
        y: f32,
        width: f32,
        inherited: &CssStyle,
        details: DetailsContext,
    ) -> f32 {
        let static_flow_offset = self.current_static_flow_offset();
        let mut layout = LayoutContext::new(x, y, width, inherited, details);
        layout.static_flow_offset = static_flow_offset;
        self.render_nodes_with_static_flow_offset(nodes, layout)
    }

    pub(in crate::renderer::backends::html_interactive) fn render_nodes_with_static_flow_offset(
        &mut self,
        nodes: &[HtmlDocumentNode],
        layout: LayoutContext<'_>,
    ) -> f32 {
        let static_flow_offset = layout.static_flow_offset;
        self.ownership.static_flow_offsets.push(static_flow_offset);
        let bottom = self.render_nodes_body(
            nodes,
            layout.x,
            layout.y,
            layout.width,
            layout.style,
            layout.details,
        );
        let popped = self.ownership.static_flow_offsets.pop();
        debug_assert_eq!(popped, Some(static_flow_offset));
        bottom
    }

    pub(in crate::renderer::backends::html_interactive) fn current_static_flow_offset(
        &self,
    ) -> (f32, f32) {
        self.ownership
            .static_flow_offsets
            .last()
            .copied()
            .unwrap_or((0.0, 0.0))
    }

    fn render_nodes_body(
        &mut self,
        nodes: &[HtmlDocumentNode],
        x: f32,
        y: f32,
        width: f32,
        inherited: &CssStyle,
        details: DetailsContext,
    ) -> f32 {
        let mut inline = InlineFlowState::new(x, y, width);
        let mut previous_block_bottom_margin = 0.0;
        let mut previous_block_collapsible = false;
        for index in visible_inline_indices(nodes) {
            render_margin_node(
                self,
                &mut MarginRenderContext {
                    nodes,
                    index,
                    inherited,
                    details,
                    inline: &mut inline,
                    previous_block_bottom_margin: &mut previous_block_bottom_margin,
                    previous_block_collapsible: &mut previous_block_collapsible,
                },
            );
        }
        rendered_bottom(&inline, inherited)
    }
}

fn rendered_bottom(inline: &InlineFlowState, inherited: &CssStyle) -> f32 {
    let bottom = inline.bottom();
    if inherited.establishes_block_formatting_context() {
        bottom.max(inline.float_bottom())
    } else {
        bottom
    }
}

fn render_margin_node(renderer: &mut HtmlLayoutRenderer, context: &mut MarginRenderContext<'_>) {
    prepare_inline_line(renderer, context);
    let had_inline_content = context.inline.has_items;
    adjust_margin_start(
        context.nodes,
        context.index,
        context.inherited,
        had_inline_content,
        *context.previous_block_collapsible,
        *context.previous_block_bottom_margin,
        context.inline,
    );
    renderer.render_inline_or_block_node(
        context.nodes,
        context.index,
        context.inherited,
        context.details,
        context.inline,
        None,
    );
    remember_margin_state(
        context.nodes,
        context.index,
        context.inherited,
        had_inline_content,
        context.previous_block_bottom_margin,
        context.previous_block_collapsible,
        context.inline.width,
    );
}

fn prepare_inline_line(renderer: &HtmlLayoutRenderer, context: &mut MarginRenderContext<'_>) {
    if !context.inline.has_items {
        context.inline.resolve_line_metrics(
            &context.nodes[context.index..],
            context.inherited,
            &renderer.clickable_nodes,
        );
    }
}

fn adjust_margin_start(
    nodes: &[HtmlDocumentNode],
    index: usize,
    inherited: &CssStyle,
    had_inline_content: bool,
    previous_block_collapsible: bool,
    previous_block_bottom_margin: f32,
    inline: &mut InlineFlowState,
) {
    if !had_inline_content
        && previous_block_collapsible
        && parent_allows_collapse(inherited)
        && let Some(current) = block_margins(&nodes[index], inherited, inline.width)
    {
        inline.y -= collapsed_margin_overlap(previous_block_bottom_margin, current.top);
    }
}

fn remember_margin_state(
    nodes: &[HtmlDocumentNode],
    index: usize,
    inherited: &CssStyle,
    had_inline_content: bool,
    previous_block_bottom_margin: &mut f32,
    previous_block_collapsible: &mut bool,
    inline_size: f32,
) {
    if matches!(&nodes[index], HtmlDocumentNode::Text(text) if text.chars().all(super::super::super::layout_text::is_css_whitespace))
    {
        return;
    }
    if !had_inline_content
        && let Some(current) = block_margins(&nodes[index], inherited, inline_size)
    {
        (*previous_block_bottom_margin, *previous_block_collapsible) = (current.bottom, true);
        return;
    }
    (*previous_block_bottom_margin, *previous_block_collapsible) = (0.0, false);
}

#[cfg(test)]
#[path = "layout_inline_margin_tests.rs"]
mod tests;
