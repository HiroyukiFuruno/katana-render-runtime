use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout_text::is_css_whitespace;
use super::super::style::{CssPosition, CssStyle};
use super::list::ListItemMarker;

#[derive(Clone, Copy)]
pub(super) struct FlowItem<'a> {
    pub(super) node: &'a HtmlDocumentNode,
    pub(super) marker: Option<ListItemMarker>,
}

pub(super) struct FlowItemPartition<'a> {
    pub(super) in_flow: Vec<FlowItem<'a>>,
    pub(super) positioned: Vec<FlowItem<'a>>,
}

pub(super) fn partition_flow_items<'a>(
    children: &'a [HtmlDocumentNode],
    inherited: &CssStyle,
    ordered_list: Option<bool>,
) -> FlowItemPartition<'a> {
    let mut partition = FlowItemPartition {
        in_flow: Vec::new(),
        positioned: Vec::new(),
    };
    let mut list_index = 0;
    for child in children {
        if ordered_list.is_some() && !is_direct_list_item(child) {
            continue;
        }
        if let Some((item, positioned)) =
            next_flow_item(child, inherited, ordered_list, &mut list_index)
        {
            partition.push(item, positioned);
        }
    }
    partition
}

impl<'a> FlowItemPartition<'a> {
    fn push(&mut self, item: FlowItem<'a>, positioned: bool) {
        if positioned {
            self.positioned.push(item);
        } else {
            self.in_flow.push(item);
        }
    }
}

fn next_flow_item<'a>(
    child: &'a HtmlDocumentNode,
    inherited: &CssStyle,
    ordered_list: Option<bool>,
    list_index: &mut usize,
) -> Option<(FlowItem<'a>, bool)> {
    match child {
        HtmlDocumentNode::Text(text) if text.chars().all(is_css_whitespace) => None,
        HtmlDocumentNode::Text(_) => Some((
            FlowItem {
                node: child,
                marker: None,
            },
            false,
        )),
        HtmlDocumentNode::Element {
            tag, attributes, ..
        } => element_flow_item(child, tag, attributes, inherited, ordered_list, list_index),
    }
}

fn element_flow_item<'a>(
    child: &'a HtmlDocumentNode,
    tag: &str,
    attributes: &[(String, String)],
    inherited: &CssStyle,
    ordered_list: Option<bool>,
    list_index: &mut usize,
) -> Option<(FlowItem<'a>, bool)> {
    let style = CssStyle::from_element(tag, attributes, inherited);
    (style.display != taffy::prelude::Display::None).then(|| {
        let marker = ListItemMarker::for_index(ordered_list, *list_index);
        *list_index += usize::from(marker.is_some());
        let positioned = matches!(style.position, CssPosition::Absolute | CssPosition::Fixed);
        (
            FlowItem {
                node: child,
                marker,
            },
            positioned,
        )
    })
}

fn is_direct_list_item(node: &HtmlDocumentNode) -> bool {
    matches!(node, HtmlDocumentNode::Element { tag, .. } if tag == "li")
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, HtmlDocumentNode, partition_flow_items};

    #[test]
    fn ordered_flow_list_does_not_number_formatting_whitespace() {
        let nodes = [
            HtmlDocumentNode::Text(" \n ".into()),
            HtmlDocumentNode::Element {
                node_id: 1,
                tag: "li".into(),
                attributes: Vec::new(),
                children: Vec::new(),
            },
        ];
        let flow = partition_flow_items(&nodes, &CssStyle::browser_default(), Some(true));
        assert_eq!(flow.in_flow.len(), 1);
        assert_eq!(flow.in_flow[0].marker.map(|marker| marker.index), Some(1));
        assert!(flow.positioned.is_empty());
    }
}
