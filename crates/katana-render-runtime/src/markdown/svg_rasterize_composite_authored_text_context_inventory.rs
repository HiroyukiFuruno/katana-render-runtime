use std::collections::HashMap;

use resvg::usvg::roxmltree::Node;

pub(super) fn text_occurrences(nodes: &[Node<'_, '_>]) -> HashMap<String, usize> {
    let mut counts = HashMap::new();
    for node in nodes {
        *counts.entry(source_text(*node)).or_insert(0) += 1;
    }
    counts
}

pub(super) fn source_text(root: Node<'_, '_>) -> String {
    root.descendants()
        .filter(|node| node.is_text())
        .filter_map(|node| node.text())
        .collect()
}

#[cfg(test)]
#[path = "svg_rasterize_composite_authored_text_context_inventory_tests.rs"]
mod tests;
