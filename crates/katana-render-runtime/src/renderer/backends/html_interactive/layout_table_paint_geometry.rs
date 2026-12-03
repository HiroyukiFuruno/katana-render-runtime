use super::super::super::document::TablePlacement;
use super::super::super::style::{CssStyle, CssVerticalAlign};
use super::super::super::types::ElementBox;
use super::super::super::types::TableCellLayout;
use super::super::geometry::{table_cell_paint_bounds, table_track_extent};
use super::super::table_border_spacing;

pub(super) fn update_table_element_box(
    element: &mut ElementBox,
    node_id: u64,
    style: &CssStyle,
    bounds: (f32, f32, f32, f32),
    union: bool,
    clip_axes: (bool, bool),
) {
    let (x, y, width, height) = union_bounds(element, bounds, union);
    element.x = x;
    element.y = y;
    element.width = width;
    element.height = height;
    element.transformed_corners = ElementBox::rectangle_corners(x, y, width, height);
    element.overflow_clip_axes = clip_axes;
    element.padding_edge =
        super::super::super::layout_element::padding_edge(node_id, x, y, width, height, style)
            .with_active_axes(clip_axes);
}

fn union_bounds(
    element: &ElementBox,
    bounds: (f32, f32, f32, f32),
    union: bool,
) -> (f32, f32, f32, f32) {
    let (x, y, width, height) = bounds;
    if !union {
        return bounds;
    }
    let left = element.x.min(x);
    let top = element.y.min(y);
    let right = (element.x + element.width).max(x + width);
    let bottom = (element.y + element.height).max(y + height);
    (left, top, right - left, bottom - top)
}

pub(super) fn table_cell_content_offset(
    alignment: CssVerticalAlign,
    row_height: f32,
    cell_height: f32,
) -> f32 {
    let free_space = (row_height - cell_height).max(0.0);
    match alignment {
        CssVerticalAlign::Top | CssVerticalAlign::Baseline => 0.0,
        CssVerticalAlign::Middle => free_space / 2.0,
        CssVerticalAlign::Bottom => free_space,
    }
}

pub(super) fn table_row_cell_layout<'a>(
    layout: TableCellLayout<'a>,
    placement: TablePlacement,
    column_widths: &[f32],
    row_heights: &[f32],
) -> TableCellLayout<'a> {
    let start = placement.column.min(column_widths.len());
    let width = table_track_extent(column_widths, start, placement.colspan, layout.style);
    let x = layout.x
        + column_widths[..start].iter().sum::<f32>()
        + start as f32 * table_border_spacing(layout.style);
    let height = table_track_extent(row_heights, placement.row, placement.rowspan, layout.style);
    TableCellLayout {
        x,
        width,
        height,
        ..layout
    }
}

pub(super) fn table_cell_layouts<'a>(
    layout: TableCellLayout<'a>,
    placement: TablePlacement,
    column_widths: &[f32],
    row_heights: &[f32],
    style: &CssStyle,
) -> (TableCellLayout<'a>, (f32, f32, f32, f32)) {
    let cell_layout = table_row_cell_layout(layout, placement, column_widths, row_heights);
    let row_layout = TableCellLayout {
        height: layout.height,
        ..cell_layout
    };
    (cell_layout, table_cell_paint_bounds(&row_layout, style))
}
