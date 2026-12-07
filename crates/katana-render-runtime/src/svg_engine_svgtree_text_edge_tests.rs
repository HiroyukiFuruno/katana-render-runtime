use super::{Document, TextEdge, trim_node_edge};

#[test]
fn trimming_a_non_text_node_preserves_its_element() -> Result<(), String> {
    let source =
        r#"<svg xmlns="http://www.w3.org/2000/svg"><rect id="box" width="8" height="4"/></svg>"#;
    let xml = roxmltree::Document::parse(source).map_err(|error| error.to_string())?;
    let mut document = Document::parse_tree(&xml, None).map_err(|error| error.to_string())?;
    let id = document.element_by_id("box").ok_or("rect missing")?.id;
    for edge in [TextEdge::First, TextEdge::Last] {
        trim_node_edge(&mut document, id, edge);
        assert_eq!(
            document.element_by_id("box").ok_or("rect disappeared")?.id,
            id
        );
    }
    Ok(())
}
