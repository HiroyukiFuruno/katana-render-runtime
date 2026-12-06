use super::{CssStyle, HtmlDocumentNode, HtmlLayoutRenderer, InlineFlowState};

impl HtmlLayoutRenderer {
    pub(super) fn render_explicit_break(
        &mut self,
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        inline: &mut InlineFlowState,
    ) -> bool {
        if !matches!(node, HtmlDocumentNode::Element { tag, .. } if tag == "br") {
            return false;
        }
        let line_height = inherited
            .line_height
            .max(inline.root_line_height().unwrap_or(0.0));
        self.render_inline_break(line_height, inline);
        true
    }

    fn render_inline_break(&mut self, line_height: f32, inline: &mut InlineFlowState) {
        self.record_inline_fragment(inline.cursor_x, inline.y, 0.0, line_height);
        inline.y = inline.bottom.max(inline.y + line_height);
        inline.cursor_x = inline.x;
        inline.bottom = inline.y;
        inline.has_items = false;
        inline.line_start_aligned = false;
        inline.pending_space_width = None;
        inline.line_plan_stale = true;
    }
}
