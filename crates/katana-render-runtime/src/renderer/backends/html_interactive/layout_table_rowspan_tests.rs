use super::super::document::TablePlacement;
use super::content::{MeasuredTableCell, MeasuredTableRow, TableCellMeasurement};
use super::{CssStyle, TableCell};
use crate::renderer::backends::html_document::HtmlDocumentNode;

#[test]
fn rowspan_height_is_added_to_the_last_occupied_row() {
    let cell = simple_cell();
    let rows = [
        measured_row(&cell, 0, 2, 60.0),
        measured_row(&cell, 1, 1, 20.0),
    ];
    let mut style = CssStyle::browser_default();
    assert_eq!(
        super::rows::table_row_heights_for_test(&rows, &style),
        [0.0, 58.0]
    );
    style.border_collapse = true;
    assert_eq!(
        super::rows::table_row_heights_for_test(&rows, &style),
        [0.0, 60.0]
    );
}

fn simple_cell() -> TableCell {
    TableCell {
        tag: "td".to_string(),
        attributes: Vec::new(),
        row_attributes: Vec::new(),
        row_group_tag: None,
        row_group_attributes: Vec::new(),
        element_ids: None,
        children: vec![HtmlDocumentNode::Text("x".to_string())],
    }
}

fn measured_row(cell: &TableCell, row: usize, rowspan: usize, height: f32) -> MeasuredTableRow<'_> {
    MeasuredTableRow {
        height,
        cells: vec![MeasuredTableCell {
            cell,
            placement: TablePlacement {
                row,
                column: row,
                rowspan,
                colspan: 1,
            },
            measurement: TableCellMeasurement {
                outer_height: height,
                minimum_row_height: 0.0,
            },
        }],
    }
}
