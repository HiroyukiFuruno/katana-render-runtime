use super::super::style::{CssStyle, CssWritingMode};
use super::{InlineEvent, VerticalInlinePlan};
use crate::renderer::backends::html_document::HtmlDocumentNode;
use std::rc::Rc;

impl VerticalInlinePlan {
    pub(super) fn add_element(
        &mut self,
        node_id: u64,
        tag: &str,
        attributes: &[(String, String)],
        children: &[HtmlDocumentNode],
        inherited: &Rc<CssStyle>,
    ) {
        let mut style = CssStyle::from_element(tag, attributes, inherited);
        if style.display == taffy::style::Display::None {
            return;
        }
        let block = is_block_tag(tag) && !style.inline_block;
        let end = block_margin(style.text_flow.writing_mode, &style, false);
        if block {
            self.start_block_column(block_margin(style.text_flow.writing_mode, &style, true));
        }
        style.resolve_text_line_height(children);
        self.events.push(InlineEvent::Enter(node_id));
        self.add_nodes(children, &Rc::new(style));
        self.events.push(InlineEvent::Leave(node_id));
        if block {
            self.finish_block_column(end);
            self.previous_block_end_margin = Some(end);
        }
    }

    fn start_block_column(&mut self, margin: f32) {
        let overlap = self
            .previous_block_end_margin
            .take()
            .map_or(0.0, |previous| {
                margin + previous
                    - super::super::layout_block_margin::collapsed_margin(previous, margin)
            });
        self.finish_block_column(margin - overlap);
    }

    fn finish_block_column(&mut self, margin: f32) {
        if self.inline_end > 0.0 {
            self.columns.finish_column(0.0);
        }
        self.columns.advance_block(margin);
        self.inline_end = 0.0;
        self.pending_space = None;
    }
}

fn is_block_tag(tag: &str) -> bool {
    matches!(tag, "p" | "h1" | "h2" | "h3" | "h4" | "h5" | "h6")
}

fn block_margin(mode: CssWritingMode, style: &CssStyle, start: bool) -> f32 {
    match (mode, start) {
        (CssWritingMode::VerticalRl, true) => style.margin_right,
        (CssWritingMode::VerticalRl, false) => style.margin_left,
        (_, true) => style.margin_left,
        (_, false) => style.margin_right,
    }
}

#[cfg(test)]
mod tests {
    use super::super::{CssStyle, HtmlDocumentNode, VerticalInlinePlan};

    #[test]
    fn adjacent_vertical_blocks_collapse_logical_margins_with_wrapped_lines() {
        let nodes = [
            block(1, "margin:0 12px 0 16.08px", "wrapped first paragraph text"),
            block(
                2,
                "margin:0 12px 0 16.08px",
                "wrapped second paragraph text",
            ),
        ];
        let style = CssStyle::from_attributes(
            &[(
                "style".to_string(),
                "writing-mode:vertical-lr;font-size:12px".to_string(),
            )],
            &CssStyle::browser_default(),
        );
        let plan = VerticalInlinePlan::new(&nodes, &style, 30.0);
        let no_margin = [
            block(3, "margin:0", "wrapped first paragraph text"),
            block(4, "margin:0", "wrapped second paragraph text"),
        ];
        let baseline = VerticalInlinePlan::new(&no_margin, &style, 30.0);

        assert!((plan.width() - baseline.width() - 44.16).abs() < 0.01);
    }

    fn block(node_id: u64, margin: &str, text: &str) -> HtmlDocumentNode {
        HtmlDocumentNode::Element {
            node_id,
            tag: "p".to_string(),
            attributes: vec![("style".to_string(), margin.to_string())],
            children: vec![HtmlDocumentNode::Text(text.to_string())],
        }
    }
}
