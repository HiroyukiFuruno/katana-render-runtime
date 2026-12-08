use super::*;

#[test]
fn legacy_table_cellpadding_sets_row_height_but_author_padding_wins() {
    let cell = legacy_padding_cell();
    let table = CssStyle::from_element(
        "table",
        &[("cellpadding".to_string(), "2".to_string())],
        &CssStyle::browser_default(),
    );
    let authored = TableCell {
        attributes: vec![("style".to_string(), "padding:0".to_string())],
        ..cell.clone()
    };
    let left_override = TableCell {
        attributes: vec![("style".to_string(), "padding-left:0".to_string())],
        ..cell.clone()
    };
    let padded = table_cell_height(&cell, 0, 200.0, &table, 0.0);
    let unpadded = table_cell_height(&authored, 0, 200.0, &table, 0.0);
    assert!(
        (padded - unpadded - 4.0).abs() < 0.001,
        "padded={padded}, unpadded={unpadded}"
    );
    let overridden = table_cell_style(&left_override, 0, &table);
    assert_eq!(overridden.padding_left, 0.0);
    assert_eq!(overridden.padding_top, 2.0);
}

fn legacy_padding_cell() -> TableCell {
    TableCell {
        tag: "td".to_string(),
        attributes: Vec::new(),
        row_attributes: Vec::new(),
        row_group_tag: Some("tbody".to_string()),
        row_group_attributes: Vec::new(),
        element_ids: None,
        children: vec![HtmlDocumentNode::Text("row".to_string())],
    }
}
