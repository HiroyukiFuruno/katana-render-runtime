use super::{CssStyle, CssWhiteSpace, HtmlDocumentNode, TableIntrinsic, inline_metrics};

pub(super) fn min_content_width(children: &[HtmlDocumentNode], inherited: &CssStyle) -> f32 {
    let mut lines = vec![0.0];
    for child in children {
        append_width(
            child,
            &inline_metrics::child_style(child, inherited),
            &mut lines,
        );
    }
    lines.into_iter().fold(0.0, f32::max)
}

fn append_width(node: &HtmlDocumentNode, style: &CssStyle, lines: &mut Vec<f32>) {
    match node {
        HtmlDocumentNode::Text(text) => append_text(text, style, lines),
        HtmlDocumentNode::Element { tag, .. } if tag == "br" => lines.push(0.0),
        HtmlDocumentNode::Element { .. }
            if style.white_space != CssWhiteSpace::NoWrap || style.inline_atomic =>
        {
            append_element(node, style, lines);
        }
        HtmlDocumentNode::Element { children, .. } => {
            let first_line = lines.len() - 1;
            for child in children {
                append_width(child, &inline_metrics::child_style(child, style), lines);
            }
            let outer = style.intrinsic_outer_width(0.0);
            for line in &mut lines[first_line..] {
                *line += outer;
            }
        }
    }
}

fn append_text(text: &str, style: &CssStyle, lines: &mut [f32]) {
    if let Some(line) = lines.last_mut() {
        *line += inline_metrics::table_no_wrap_text_width(text, style);
    }
}

fn append_element(node: &HtmlDocumentNode, style: &CssStyle, lines: &mut [f32]) {
    if let Some(line) = lines.last_mut() {
        *line += TableIntrinsic::min_content_width(node, style);
    }
}

#[cfg(test)]
mod tests {
    use super::{append_element, append_text, min_content_width};
    use crate::renderer::backends::html_document::HtmlDocumentNode;
    use crate::renderer::backends::html_interactive::style::{CssStyle, CssWhiteSpace};

    #[test]
    fn nowrap_text_contributes_to_the_current_intrinsic_line() {
        let mut style = CssStyle::browser_default();
        style.white_space = CssWhiteSpace::NoWrap;
        let text = HtmlDocumentNode::Text("wide text".to_owned());

        assert!(min_content_width(&[text], &style) > 0.0);
    }

    #[test]
    fn empty_line_buffer_ignores_intrinsic_contributions() {
        let style = CssStyle::browser_default();
        let node = HtmlDocumentNode::Text("text".to_owned());
        let mut lines = [];
        append_text("text", &style, &mut lines);
        append_element(&node, &style, &mut lines);
        assert!(lines.is_empty());
    }

    #[test]
    fn nowrap_nested_element_contributes_as_one_atomic_intrinsic_run() {
        let mut style = CssStyle::browser_default();
        style.white_space = CssWhiteSpace::NoWrap;
        let nested = HtmlDocumentNode::Element {
            node_id: 1,
            tag: "span".to_owned(),
            attributes: vec![("style".to_owned(), "display:inline-flex".to_owned())],
            children: vec![HtmlDocumentNode::Text("nested".to_owned())],
        };
        let width = min_content_width(std::slice::from_ref(&nested), &style);
        let text_width = min_content_width(&[HtmlDocumentNode::Text("nested".to_owned())], &style);

        assert!(width >= text_width);
    }
}
