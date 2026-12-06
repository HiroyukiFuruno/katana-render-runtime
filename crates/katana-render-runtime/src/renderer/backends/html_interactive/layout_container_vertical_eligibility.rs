use crate::renderer::backends::html_document::HtmlDocumentNode;
use crate::renderer::backends::html_interactive::document::attribute;
use crate::renderer::backends::html_interactive::layout::HtmlLayoutRenderer;
use crate::renderer::backends::html_interactive::style::CssStyle;

pub(super) fn inline_children(
    nodes: &[HtmlDocumentNode],
    style: &CssStyle,
    renderer: &HtmlLayoutRenderer,
) -> bool {
    nodes.iter().all(|node| match node {
        HtmlDocumentNode::Text(_) => true,
        HtmlDocumentNode::Element { tag, .. } if tag == "br" => true,
        HtmlDocumentNode::Element {
            node_id,
            tag,
            attributes,
            children,
        } => supported_child(*node_id, tag, attributes, children, style, renderer),
    })
}

fn supported_child(
    node_id: u64,
    tag: &str,
    attributes: &[(String, String)],
    children: &[HtmlDocumentNode],
    parent: &CssStyle,
    renderer: &HtmlLayoutRenderer,
) -> bool {
    let child = CssStyle::from_element(tag, attributes, parent);
    if child.display == taffy::style::Display::None {
        return true;
    }
    let safe = !child.inline_atomic
        && !matches!(tag, "a" | "label")
        && !renderer.clickable_nodes.contains(&node_id)
        && attribute(attributes, "onclick").is_none()
        && child.text_flow.writing_mode == parent.text_flow.writing_mode;
    safe && (supported_block(tag)
        && safe_block_style(&child)
        && inline_children(children, &child, renderer)
        || (child.inline_block && inline_children(children, &child, renderer)))
}

fn safe_block_style(style: &CssStyle) -> bool {
    style.has_plain_static_box()
}

fn supported_block(tag: &str) -> bool {
    matches!(tag, "p" | "h1" | "h2" | "h3" | "h4" | "h5" | "h6")
}
