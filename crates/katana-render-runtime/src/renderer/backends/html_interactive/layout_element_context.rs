use super::super::super::html_document::HtmlDocumentNode;
use super::super::style::CssStyle;
use super::super::types::{DetailsContext, LayoutContext};
use super::HtmlLayoutRenderer;

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn render_node_with_percentage_padding_inline_size(
        &mut self,
        node: &HtmlDocumentNode,
        x: f32,
        y: f32,
        width: f32,
        percentage_padding_inline_size: f32,
        inherited: &CssStyle,
        details: DetailsContext,
    ) -> f32 {
        let static_flow_offset = self.current_static_flow_offset();
        self.render_node_with_layout_context(
            node,
            LayoutContext::new(x, y, width, inherited, details)
                .with_percentage_padding_inline_size(percentage_padding_inline_size)
                .with_static_flow_offset(static_flow_offset.0, static_flow_offset.1),
        )
    }
}
