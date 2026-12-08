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

#[test]
fn nonspanning_cell_sets_base_height_in_a_row_with_rowspan() {
    let cell = simple_cell();
    let mut row = measured_row(&cell, 0, 2, 60.0);
    row.cells
        .push(measured_row(&cell, 0, 1, 20.0).cells.remove(0));
    let rows = [row, measured_row(&cell, 1, 1, 10.0)];
    assert_eq!(
        super::rows::table_row_heights_for_test(&rows, &CssStyle::browser_default()),
        [20.0, 38.0]
    );
}

#[test]
fn short_spanning_cell_does_not_expand_taller_rows() {
    const ROW_HEIGHT: f32 = 30.0;
    const SPAN_HEIGHT: f32 = 20.0;
    let cell = simple_cell();
    let mut first = measured_row(&cell, 0, 2, SPAN_HEIGHT);
    first
        .cells
        .push(measured_row(&cell, 0, 1, ROW_HEIGHT).cells.remove(0));
    let rows = [first, measured_row(&cell, 1, 1, ROW_HEIGHT)];
    assert_eq!(
        super::rows::table_row_heights_for_test(&rows, &CssStyle::browser_default()),
        [ROW_HEIGHT, ROW_HEIGHT]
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

#[test]
fn spanned_table_distributes_declared_and_flexible_columns() {
    let rows = vec![
        vec![grid_cell("padding:0", Some("2"), "")],
        vec![
            grid_cell("width:60px;padding:0", None, ""),
            grid_cell("padding:0", None, ""),
        ],
    ];
    let grid = super::TableGrid::from_rows(&rows);
    let style = CssStyle::browser_default();
    let (_, _, widths) = super::geometry::table_geometry(&rows, &grid, 306.0, &style);
    assert_eq!(widths.len(), 2);
    assert!((widths[0] - 60.0).abs() < 0.01, "{widths:?}");
    assert!(
        (widths.iter().sum::<f32>() - 300.0).abs() < 0.01,
        "{widths:?}"
    );
}

#[test]
fn spanned_table_respects_intrinsic_width_when_space_is_constrained() {
    let rows = vec![vec![grid_cell("padding:0", Some("2"), "unbreakableword")]];
    let grid = super::TableGrid::from_rows(&rows);
    let style = CssStyle::browser_default();
    let (_, _, widths) = super::geometry::table_geometry(&rows, &grid, 16.0, &style);
    assert_eq!(widths.len(), 2);
    assert!(widths.iter().all(|width| *width > 0.0), "{widths:?}");
    assert!(widths.iter().sum::<f32>() > 10.0, "{widths:?}");
}

#[test]
fn spanned_table_combines_percentage_fixed_and_flexible_columns() {
    let rows = vec![
        vec![grid_cell("padding:0", Some("3"), "")],
        vec![
            grid_cell("width:25%;padding:0", None, ""),
            grid_cell("width:100px;padding:0", None, ""),
            grid_cell("padding:0", None, ""),
        ],
    ];
    let widths = grid_widths(&rows, 308.0);
    assert_eq!(widths, [75.0, 100.0, 125.0]);
}

#[test]
fn spanned_table_allows_zero_flexible_remainder() {
    let rows = vec![
        vec![grid_cell("padding:0", Some("3"), "")],
        vec![
            grid_cell("width:150px;padding:0", None, ""),
            grid_cell("width:50%;padding:0", None, ""),
            grid_cell("padding:0", None, ""),
        ],
    ];
    let widths = grid_widths(&rows, 308.0);
    assert_eq!(widths, [150.0, 150.0, 0.0]);
}

#[test]
fn spanned_table_uses_largest_declared_width_for_each_column() {
    let rows = vec![
        vec![grid_cell("padding:0", Some("2"), "")],
        vec![
            grid_cell("width:40px;padding:0", None, ""),
            grid_cell("padding:0", None, ""),
        ],
        vec![
            grid_cell("width:80px;padding:0", None, ""),
            grid_cell("padding:0", None, ""),
        ],
    ];
    let widths = grid_widths(&rows, 206.0);
    assert_eq!(widths, [80.0, 120.0]);
}

fn grid_widths(rows: &[Vec<TableCell>], width: f32) -> Vec<f32> {
    let grid = super::TableGrid::from_rows(rows);
    super::geometry::table_geometry(rows, &grid, width, &CssStyle::browser_default()).2
}

fn grid_cell(style: &str, colspan: Option<&str>, text: &str) -> TableCell {
    let mut cell = simple_cell();
    cell.attributes
        .push(("style".to_string(), style.to_string()));
    if let Some(span) = colspan {
        cell.attributes
            .push(("colspan".to_string(), span.to_string()));
    }
    cell.children = if text.is_empty() {
        Vec::new()
    } else {
        vec![HtmlDocumentNode::Text(text.to_string())]
    };
    cell
}
