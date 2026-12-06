use super::{CssStyle, HtmlLayoutRenderer, TableCell};
use crate::renderer::backends::html_browser::HtmlBrowserViewport;
use crate::renderer::backends::html_document::HtmlDocumentNode;
use crate::renderer::backends::html_interactive::document::TableElementIds;
use std::collections::HashMap;

fn test_renderer() -> HtmlLayoutRenderer {
    const VIEWPORT_WIDTH: u32 = 320;
    const VIEWPORT_HEIGHT: u32 = 240;
    HtmlLayoutRenderer::new(
        HtmlBrowserViewport {
            width: VIEWPORT_WIDTH,
            height: VIEWPORT_HEIGHT,
            device_scale_factor: 1.0,
        },
        0.0,
        &HashMap::new(),
        None,
    )
}

fn table_cell_with_ids(
    element_ids: Option<TableElementIds>,
    children: Vec<HtmlDocumentNode>,
) -> TableCell {
    TableCell {
        tag: "td".to_string(),
        attributes: Vec::new(),
        row_attributes: Vec::new(),
        row_group_tag: None,
        row_group_attributes: Vec::new(),
        element_ids,
        children,
    }
}

fn element_bounds(renderer: &HtmlLayoutRenderer, node_id: u64) -> Result<(f32, f32), String> {
    renderer
        .element_boxes
        .iter()
        .find(|element| element.node_id == node_id)
        .map(|element| (element.y, element.height))
        .ok_or_else(|| format!("missing table element box: {node_id}"))
}

fn static_offset_table_nodes() -> Vec<HtmlDocumentNode> {
    vec![HtmlDocumentNode::Element {
        node_id: 1,
        tag: "tbody".to_string(),
        attributes: Vec::new(),
        children: vec![HtmlDocumentNode::Element {
            node_id: 2,
            tag: "tr".to_string(),
            attributes: Vec::new(),
            children: vec![HtmlDocumentNode::Element {
                node_id: 3,
                tag: "td".to_string(),
                attributes: Vec::new(),
                children: Vec::new(),
            }],
        }],
    }]
}

#[test]
fn anonymous_table_cells_do_not_create_dom_bounds() {
    let mut renderer = test_renderer();
    let cell = table_cell_with_ids(None, Vec::new());
    let style = CssStyle::browser_default();

    renderer.record_table_element_boxes(
        &cell,
        None,
        &style,
        &style,
        (0.0, 0.0, 10.0, 10.0),
        (0.0, 0.0, 10.0, 10.0),
    );

    assert!(renderer.element_boxes.is_empty());
}

#[test]
fn table_rows_keep_row_track_bounds_when_a_cell_spans_rows() -> Result<(), String> {
    let mut renderer = test_renderer();
    let cell = table_cell_with_ids(
        Some(TableElementIds {
            cell: 3,
            row: 2,
            row_group: None,
        }),
        vec![HtmlDocumentNode::Text("A".to_string())],
    );
    let style = CssStyle::browser_default();

    renderer.record_table_element_boxes(
        &cell,
        None,
        &style,
        &style,
        (0.0, 0.0, 10.0, 100.0),
        (0.0, 0.0, 10.0, 50.0),
    );

    assert_eq!(element_bounds(&renderer, 2)?, (0.0, 50.0));
    assert_eq!(element_bounds(&renderer, 3)?, (0.0, 100.0));
    Ok(())
}

#[test]
fn table_element_boxes_preserve_static_flow_offset() {
    let mut renderer = test_renderer();
    let style = CssStyle::browser_default();

    renderer.render_table(
        &static_offset_table_nodes(),
        0.0,
        0.0,
        100.0,
        &style,
        (7.0, 11.0),
    );

    let table_boxes = renderer
        .element_boxes
        .iter()
        .filter(|element| element.node_id == 2 || element.node_id == 3)
        .collect::<Vec<_>>();
    assert_eq!(table_boxes.len(), 2);
    assert!(
        table_boxes
            .iter()
            .all(|element| element.static_flow_offset == (7.0, 11.0))
    );
}
