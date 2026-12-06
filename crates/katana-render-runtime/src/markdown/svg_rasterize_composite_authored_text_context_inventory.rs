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
mod tests {
    use super::text_occurrences;

    #[test]
    fn text_inventory_counts_repeated_nested_content() -> Result<(), String> {
        let xml = "<svg><text>A<tspan>B</tspan></text><text>AB</text><text>C</text></svg>";
        let document = roxmltree::Document::parse(xml).map_err(|error| error.to_string())?;
        let nodes: Vec<_> = document
            .descendants()
            .filter(|node| node.has_tag_name("text"))
            .collect();
        let counts = text_occurrences(&nodes);
        assert_eq!(counts.get("AB"), Some(&2));
        assert_eq!(counts.get("C"), Some(&1));
        Ok(())
    }
}
