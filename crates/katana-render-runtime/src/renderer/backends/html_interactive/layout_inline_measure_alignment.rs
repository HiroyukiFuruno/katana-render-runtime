use super::super::super::super::html_document::HtmlDocumentNode;
use super::super::super::style::{CssStyle, CssTextAlign};
use super::super::following::is_hidden_inline_node;
use super::InlineMeasurement;
use std::collections::HashSet;

impl InlineMeasurement {
    pub(in crate::renderer::backends::html_interactive) fn run_start_x(
        nodes: &[HtmlDocumentNode],
        x: f32,
        available: f32,
        style: &CssStyle,
        clickable: &HashSet<u64>,
    ) -> f32 {
        let center = match style.text_align {
            CssTextAlign::Start => return x,
            CssTextAlign::Center => true,
            CssTextAlign::End => false,
            CssTextAlign::Justify => return x,
        };
        let (width, _) = Self::first_visual_line_width(nodes, style, available, clickable);
        let remaining = (available - width.min(available)).max(0.0);
        if center {
            x + remaining / 2.0
        } else {
            x + remaining
        }
    }

    pub(super) fn first_visual_line_width(
        nodes: &[HtmlDocumentNode],
        inherited: &CssStyle,
        available: f32,
        clickable: &HashSet<u64>,
    ) -> (f32, bool) {
        let mut width = 0.0;
        for (index, node) in nodes.iter().enumerate() {
            if is_hidden_inline_node(node) {
                continue;
            }
            let (delta, ended) =
                if let Some(text) = text_before_explicit_break(node, &nodes[index + 1..]) {
                    (Self::text_width(text, inherited), true)
                } else {
                    Self::initial_node_width(node, inherited, available, clickable)
                };
            width += delta;
            if ended || width >= available {
                return (width.min(available), ended);
            }
        }
        (width, false)
    }

    fn initial_node_width(
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        available: f32,
        clickable: &HashSet<u64>,
    ) -> (f32, bool) {
        match node {
            HtmlDocumentNode::Text(text) if text.trim().is_empty() => (0.0, false),
            HtmlDocumentNode::Text(text) => (Self::text_width(text, inherited), false),
            HtmlDocumentNode::Element { tag, .. } if tag == "br" => (0.0, true),
            _ => {
                if let Some(fragment) = super::super::fragment::inline_flow_fragment(
                    node, inherited, clickable, available,
                ) {
                    return Self::first_visual_line_width(
                        fragment.children,
                        &fragment.style,
                        available,
                        clickable,
                    );
                }
                Self::node_width(node, inherited, available)
                    .map_or((0.0, true), |width| (width, false))
            }
        }
    }
}

fn text_before_explicit_break<'a>(
    node: &'a HtmlDocumentNode,
    following: &[HtmlDocumentNode],
) -> Option<&'a str> {
    let HtmlDocumentNode::Text(text) = node else {
        return None;
    };
    matches!(following.iter().find(|node| !is_hidden_inline_node(node)), Some(HtmlDocumentNode::Element {tag,..}) if tag == "br")
        .then(|| text.trim_end_matches([' ', '\t', '\n', '\r', '\u{000c}']))
}
