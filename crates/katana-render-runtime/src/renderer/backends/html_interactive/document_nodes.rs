use super::super::super::html_document::HtmlDocumentNode;
use crate::renderer::backends::html_runtime::HtmlRuntimeError;
use std::collections::HashMap;

#[path = "document_table.rs"]
mod table;
#[cfg(test)]
pub(in crate::renderer::backends::html_interactive) use table::TableElementIds;
pub(in crate::renderer::backends::html_interactive) use table::{
    TableCell, TableGrid, TablePlacement, table_rows,
};

pub(in crate::renderer::backends::html_interactive) fn attribute<'a>(
    attributes: &'a [(String, String)],
    name: &str,
) -> Option<&'a str> {
    attributes
        .iter()
        .find(|(candidate, _)| candidate.eq_ignore_ascii_case(name))
        .map(|(_, value)| value.as_str())
}

pub(in crate::renderer::backends::html_interactive) fn node_text(
    nodes: &[HtmlDocumentNode],
) -> String {
    let mut text = String::new();
    for node in nodes {
        append_node_text(node, &mut text);
    }
    text.split('\n')
        .map(|line| line.split_whitespace().collect::<Vec<_>>().join(" "))
        .collect::<Vec<_>>()
        .join("\n")
}

fn append_node_text(node: &HtmlDocumentNode, text: &mut String) {
    match node {
        HtmlDocumentNode::Text(value) => text.push_str(value),
        HtmlDocumentNode::Element { tag, children, .. } => {
            if tag == "br" {
                text.push('\n');
                return;
            }
            for child in children {
                append_node_text(child, text);
            }
        }
    }
}

pub(in crate::renderer::backends::html_interactive) fn seed_input_values(
    nodes: &[HtmlDocumentNode],
    values: &mut HashMap<u64, String>,
    textarea_value: &impl Fn(u64) -> Result<String, HtmlRuntimeError>,
) -> Result<(), HtmlRuntimeError> {
    for node in nodes {
        seed_node_input_value(node, values, textarea_value)?;
    }
    Ok(())
}

fn seed_node_input_value(
    node: &HtmlDocumentNode,
    values: &mut HashMap<u64, String>,
    textarea_value: &impl Fn(u64) -> Result<String, HtmlRuntimeError>,
) -> Result<(), HtmlRuntimeError> {
    let HtmlDocumentNode::Element {
        node_id,
        tag,
        attributes,
        children,
    } = node
    else {
        return Ok(());
    };
    if is_input_tag(tag) && !values.contains_key(node_id) {
        let value = if tag == "textarea" {
            textarea_value(*node_id)?
        } else {
            input_initial_value(attributes)
        };
        values.insert(*node_id, value);
    }
    seed_input_values(children, values, textarea_value)
}

pub(in crate::renderer::backends::html_interactive) fn is_input_tag(tag: &str) -> bool {
    tag == "input" || tag == "textarea"
}

pub(in crate::renderer::backends::html_interactive) fn input_initial_value(
    attributes: &[(String, String)],
) -> String {
    attribute(attributes, "value").unwrap_or("").to_string()
}
