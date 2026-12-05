use super::super::super::html_document::HtmlDocumentNode;
use super::super::types::LayoutContext;
use super::HtmlLayoutRenderer;

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn render_node_with_percentage_padding_inline_size(
        &mut self,
        node: &HtmlDocumentNode,
        layout: LayoutContext<'_>,
        percentage_padding_inline_size: f32,
    ) -> f32 {
        let static_flow_offset = self.current_static_flow_offset();
        self.render_node_with_layout_context(
            node,
            layout
                .with_percentage_padding_inline_size(percentage_padding_inline_size)
                .with_static_flow_offset(static_flow_offset.0, static_flow_offset.1),
        )
    }
}
