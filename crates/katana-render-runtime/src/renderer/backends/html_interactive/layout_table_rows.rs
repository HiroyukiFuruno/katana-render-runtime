use super::content::MeasuredTableRow;
use super::geometry::{TableRowLayout, row_bottom_border, table_row_cell_layout};
use super::table_border_spacing;
use super::{CssStyle, HtmlLayoutRenderer, TableCell, TableGrid};
#[path = "layout_table_row_height_distribution.rs"]
mod row_height_distribution;

struct TablePaintContext<'a> {
    column_widths: &'a [f32],
    grid: &'a TableGrid,
    heights: &'a [f32],
    style: &'a CssStyle,
}

impl HtmlLayoutRenderer {
    pub(super) fn render_table_row_sequence(
        &mut self,
        rows: &[Vec<TableCell>],
        x: f32,
        current_y: f32,
        column_widths: &[f32],
        grid: &TableGrid,
        style: &CssStyle,
    ) -> (f32, f32) {
        let measured = self.measure_table_rows(rows, column_widths, grid, style);
        let heights = table_row_heights(&measured, style);
        self.paint_table_rows(
            rows,
            &measured,
            (x, current_y),
            &TablePaintContext {
                column_widths,
                grid,
                heights: &heights,
                style,
            },
        )
    }

    fn measure_table_rows<'a>(
        &mut self,
        rows: &'a [Vec<TableCell>],
        column_widths: &[f32],
        grid: &TableGrid,
        style: &CssStyle,
    ) -> Vec<MeasuredTableRow<'a>> {
        let mut previous_border = 0.0;
        let mut measured = Vec::with_capacity(rows.len());
        for (row_index, row) in rows.iter().enumerate() {
            measured.push(self.measure_table_content_row_details_with_grid(
                row,
                row_index,
                column_widths,
                style,
                previous_border,
                grid,
            ));
            previous_border = row_bottom_border(row, row_index, style);
        }
        measured
    }

    fn paint_table_rows(
        &mut self,
        rows: &[Vec<TableCell>],
        measured: &[MeasuredTableRow<'_>],
        position: (f32, f32),
        context: &TablePaintContext<'_>,
    ) -> (f32, f32) {
        let (x, mut current_y) = position;
        let mut previous_bottom_border = 0.0;
        for (row_index, row) in rows.iter().enumerate() {
            self.paint_table_row(
                &measured[row_index],
                row_index,
                &mut current_y,
                previous_bottom_border,
                x,
                context,
            );
            previous_bottom_border = row_bottom_border(row, row_index, context.style);
        }
        (current_y, previous_bottom_border)
    }

    fn paint_table_row(
        &mut self,
        measured: &MeasuredTableRow<'_>,
        row_index: usize,
        current_y: &mut f32,
        previous_bottom_border: f32,
        x: f32,
        context: &TablePaintContext<'_>,
    ) {
        let layout = TableRowLayout {
            x,
            y: *current_y,
            column_widths: context.column_widths,
            style: context.style,
            previous_bottom_border,
        };
        self.render_table_row(
            measured,
            table_row_cell_layout(&layout, row_index, context.heights[row_index]),
            context.column_widths,
            context.grid,
            context.heights,
        );
        *current_y += context.heights[row_index] + table_border_spacing(context.style);
    }
}

fn table_row_heights(measured_rows: &[MeasuredTableRow<'_>], style: &CssStyle) -> Vec<f32> {
    let mut heights = measured_rows.iter().map(row_height).collect::<Vec<_>>();
    for row in measured_rows {
        for cell in &row.cells {
            extend_rowspan_height(&mut heights, cell, style);
        }
    }
    let proportional = row_height_distribution::all_rows_unconstrained(measured_rows, style);
    row_height_distribution::distribute_explicit_table_height(&mut heights, style, proportional);
    heights
}

#[cfg(test)]
pub(super) fn table_row_heights_for_test(
    measured_rows: &[MeasuredTableRow<'_>],
    style: &CssStyle,
) -> Vec<f32> {
    table_row_heights(measured_rows, style)
}

fn row_height(row: &MeasuredTableRow<'_>) -> f32 {
    if row.cells.iter().all(|cell| cell.placement.rowspan == 1) {
        return row.height;
    }
    row.cells
        .iter()
        .filter(|cell| cell.placement.rowspan == 1)
        .map(|cell| {
            cell.measurement
                .outer_height
                .max(cell.measurement.minimum_row_height)
        })
        .fold(0.0, f32::max)
}

fn extend_rowspan_height(
    heights: &mut [f32],
    cell: &super::content::MeasuredTableCell<'_>,
    style: &CssStyle,
) {
    let placement = cell.placement;
    if placement.rowspan <= 1 || placement.row >= heights.len() {
        return;
    }
    let end = (placement.row + placement.rowspan).min(heights.len());
    let current = heights[placement.row..end].iter().sum::<f32>()
        + table_border_spacing(style) * (end - placement.row - 1) as f32;
    let required = cell
        .measurement
        .outer_height
        .max(cell.measurement.minimum_row_height);
    if required > current {
        heights[end - 1] += required - current;
    }
}
