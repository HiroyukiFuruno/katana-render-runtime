#[cfg(test)]
use super::super::document::TableGrid;
use super::super::document::{TableCell, TablePlacement};
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::CssStyle;

pub(super) struct TableCellMeasurement {
    pub(super) outer_height: f32,
    pub(super) minimum_row_height: f32,
}

pub(super) struct MeasuredTableCell<'a> {
    pub(super) cell: &'a TableCell,
    pub(super) placement: TablePlacement,
    pub(super) measurement: TableCellMeasurement,
}

pub(super) struct MeasuredTableRow<'a> {
    pub(super) height: f32,
    pub(super) cells: Vec<MeasuredTableCell<'a>>,
}

pub(super) fn accept_table_content_measurement(
    layout_error: &mut Option<String>,
    measured: Result<f32, String>,
    inset: f32,
) -> f32 {
    match measured {
        Ok(height) => height + inset,
        Err(error) => {
            layout_error.get_or_insert(error);
            0.0
        }
    }
}

impl HtmlLayoutRenderer {
    #[cfg(test)]
    pub(super) fn measure_table_content_row(
        &mut self,
        row: &[TableCell],
        row_index: usize,
        widths: &[f32],
        inherited: &CssStyle,
        previous_border: f32,
    ) -> f32 {
        self.measure_table_content_row_details(row, row_index, widths, inherited, previous_border)
            .height
    }

    pub(super) fn insert_table_background(
        &mut self,
        index: usize,
        x: f32,
        y: f32,
        width: f32,
        bottom: f32,
        style: &CssStyle,
    ) {
        self.insert_box(index, x, y, width, (bottom - y).max(0.0), style);
    }

    #[cfg(test)]
    pub(super) fn measure_table_content_row_details<'a>(
        &mut self,
        row: &'a [TableCell],
        row_index: usize,
        widths: &[f32],
        inherited: &CssStyle,
        previous_border: f32,
    ) -> MeasuredTableRow<'a> {
        let grid = TableGrid::from_rows(&[row.to_vec()]);
        self.measure_table_content_row_details_with_grid(
            row,
            row_index,
            widths,
            inherited,
            previous_border,
            &grid,
        )
    }
}

#[cfg(test)]
#[path = "layout_table_bounds_tests.rs"]
mod bounds_tests;
#[cfg(test)]
#[path = "layout_table_content_test_support.rs"]
mod support;
#[cfg(test)]
#[path = "layout_table_content_tests.rs"]
mod tests;
