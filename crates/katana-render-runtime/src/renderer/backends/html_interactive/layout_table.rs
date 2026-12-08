use super::super::html_document::HtmlDocumentNode;
use super::document::{TableCell, TableGrid, table_rows};
use super::layout::HtmlLayoutRenderer;
use super::style::CssStyle;
#[cfg(test)]
use super::types::TableCellLayout;

const COLLAPSED_BORDER_SHARE: f32 = 0.5;
const TABLE_BORDER_SPACING: f32 = 2.0;

fn table_border_spacing(style: &CssStyle) -> f32 {
    if style.border_collapse {
        0.0
    } else {
        style
            .legacy_table_cell_spacing
            .unwrap_or(TABLE_BORDER_SPACING)
    }
}

#[path = "layout_table_cell.rs"]
mod cell;
#[path = "layout_table_content.rs"]
mod content;
#[path = "layout_table_geometry.rs"]
mod geometry;
#[path = "layout_table_measurement.rs"]
mod measurement;
#[path = "layout_table_paint.rs"]
mod paint;
#[path = "layout_table_rows.rs"]
mod rows;
#[cfg(test)]
use geometry::table_cell_height;
#[cfg(test)]
use geometry::table_cell_style;
use geometry::{
    collapsed_border_width, collapsed_outer_border, table_cell_horizontal_inset,
    table_render_geometry,
};
pub(super) fn table_cell_border_inset(width: f32, style: &CssStyle) -> f32 {
    paint::table_cell_border_inset(width, style)
}

#[cfg(test)]
pub(super) fn table_cell_paint_bounds(
    layout: &TableCellLayout<'_>,
    style: &CssStyle,
) -> (f32, f32, f32, f32) {
    geometry::table_cell_paint_bounds(layout, style)
}

#[cfg(test)]
pub(super) fn table_cell_top_inset(style: &CssStyle, previous_bottom_border: f32) -> f32 {
    paint::table_cell_top_inset(style, previous_bottom_border)
}

impl HtmlLayoutRenderer {
    pub(super) fn render_table(
        &mut self,
        children: &[HtmlDocumentNode],
        x: f32,
        y: f32,
        width: f32,
        style: &CssStyle,
        static_flow_offset: (f32, f32),
    ) -> f32 {
        let rows = table_rows(children);
        if rows.is_empty() {
            return y;
        }
        let (table_x, width, grid, left_border, column_widths) =
            table_render_geometry(&rows, x, width, style);
        let bottom = self.render_table_content(
            &rows,
            (table_x, y + style.margin_top, width, left_border),
            &column_widths,
            &grid,
            style,
            static_flow_offset,
        );
        bottom + style.margin_bottom
    }

    fn render_table_content(
        &mut self,
        rows: &[Vec<TableCell>],
        geometry: (f32, f32, f32, f32),
        column_widths: &[f32],
        grid: &TableGrid,
        style: &CssStyle,
        static_flow_offset: (f32, f32),
    ) -> f32 {
        let (table_x, table_y, width, left_border) = geometry;
        let background_index = self.svg.len();
        self.ownership.static_flow_offsets.push(static_flow_offset);
        let bottom = self.render_table_rows(
            rows,
            table_x + left_border + table_border_spacing(style),
            table_y + table_border_spacing(style),
            column_widths,
            grid,
            style,
        );
        self.paint_table_background(background_index, table_x, table_y, width, bottom, style);
        let popped = self.ownership.static_flow_offsets.pop();
        debug_assert_eq!(popped, Some(static_flow_offset));
        bottom
    }

    fn paint_table_background(
        &mut self,
        index: usize,
        x: f32,
        y: f32,
        width: f32,
        bottom: f32,
        style: &CssStyle,
    ) {
        self.capture_stacking_context_children();
        let before_background = self.svg.len();
        self.insert_table_background(index, x, y, width, bottom, style);
        self.record_stacking_background(self.svg.len() - before_background);
    }

    fn render_table_rows(
        &mut self,
        rows: &[Vec<TableCell>],
        x: f32,
        mut current_y: f32,
        column_widths: &[f32],
        grid: &TableGrid,
        style: &CssStyle,
    ) -> f32 {
        current_y += collapsed_outer_border(rows.first(), 0, style, CssStyle::border_top_width);
        let (current_y, previous_bottom_border) =
            self.render_table_row_sequence(rows, x, current_y, column_widths, grid, style);
        current_y + collapsed_border_width(previous_bottom_border, style)
    }
}

#[cfg(test)]
#[path = "layout_table_rowspan_tests.rs"]
mod rowspan_tests;
#[cfg(test)]
#[path = "layout_table_tests.rs"]
mod tests;
