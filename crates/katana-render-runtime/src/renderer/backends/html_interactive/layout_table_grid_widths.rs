use super::super::super::super::document::{TableCell, TableGrid};
use super::super::super::super::style::{CssStyle, CssWhiteSpace};
use super::distribution::enforce_minimum_widths;
use super::intrinsic::TableIntrinsic;
use super::{collapsed_border_width, table_cell_style};

pub(super) fn resolve(
    rows: &[Vec<TableCell>],
    grid: &TableGrid,
    available: f32,
    inherited: &CssStyle,
) -> Vec<f32> {
    let declared = declared_widths(rows, grid, available, inherited);
    let (minimums, max_content) = intrinsic_widths(rows, grid, inherited);
    let preferred = preferred_widths(&declared, &minimums, &max_content);
    if preferred.iter().sum::<f32>() > available {
        return enforce_minimum_widths(preferred, minimums, available);
    }
    flexible_distribution(declared, minimums, preferred, available)
}

fn intrinsic_widths(
    rows: &[Vec<TableCell>],
    grid: &TableGrid,
    inherited: &CssStyle,
) -> (Vec<f32>, Vec<f32>) {
    let mut minimums = vec![0.0; grid.columns];
    let mut max_content = vec![0.0; grid.columns];
    for (row_index, row) in rows.iter().enumerate() {
        for (cell_index, cell) in row.iter().enumerate() {
            let placement = grid.placement(row_index, cell_index);
            let (minimum, preferred) = cell_intrinsic_widths(cell, row_index, inherited);
            super::distribution::distribute_span_requirement(
                &mut minimums,
                placement.column,
                placement.colspan,
                minimum,
            );
            super::distribution::distribute_span_requirement(
                &mut max_content,
                placement.column,
                placement.colspan,
                preferred,
            );
        }
    }
    (minimums, max_content)
}

fn cell_intrinsic_widths(cell: &TableCell, row_index: usize, inherited: &CssStyle) -> (f32, f32) {
    let style = table_cell_style(cell, row_index, inherited);
    let node = super::super::super::super::super::html_document::HtmlDocumentNode::Element {
        node_id: 0,
        tag: cell.tag.clone(),
        attributes: cell.attributes.clone(),
        children: cell.children.clone(),
    };
    let minimum = TableIntrinsic::min_content_width(&node, &style).max(0.0);
    let mut nowrap_style = style.clone();
    nowrap_style.white_space = CssWhiteSpace::NoWrap;
    let preferred = TableIntrinsic::min_content_width(&node, &nowrap_style).max(0.0);
    let border = collapsed_horizontal_border(&style);
    ((minimum - border).max(0.0), (preferred - border).max(0.0))
}

fn preferred_widths(declared: &[Option<f32>], minimums: &[f32], max_content: &[f32]) -> Vec<f32> {
    declared
        .iter()
        .enumerate()
        .map(|(index, width)| width.unwrap_or(max_content[index]).max(minimums[index]))
        .collect()
}

fn flexible_distribution(
    declared: Vec<Option<f32>>,
    minimums: Vec<f32>,
    preferred: Vec<f32>,
    available: f32,
) -> Vec<f32> {
    let fixed = declared
        .iter()
        .enumerate()
        .filter_map(|(index, width)| width.map(|value| value.max(minimums[index])))
        .sum::<f32>();
    let flexible_total = preferred
        .iter()
        .enumerate()
        .filter(|(index, _)| declared[*index].is_none())
        .map(|(_, width)| *width)
        .sum::<f32>();
    let flexible = declared.iter().filter(|width| width.is_none()).count();
    let remainder = (available - fixed).max(0.0);
    distribute_flexible_widths(&declared, preferred, flexible_total, flexible, remainder)
}

fn distribute_flexible_widths(
    declared: &[Option<f32>],
    preferred: Vec<f32>,
    flexible_total: f32,
    flexible: usize,
    remainder: f32,
) -> Vec<f32> {
    preferred
        .into_iter()
        .enumerate()
        .map(|(index, width)| {
            resolve_flexible_width(declared[index], width, flexible_total, flexible, remainder)
        })
        .collect()
}

fn resolve_flexible_width(
    declared: Option<f32>,
    preferred: f32,
    flexible_total: f32,
    flexible: usize,
    remainder: f32,
) -> f32 {
    if declared.is_some() {
        return preferred;
    }
    if flexible_total <= 0.0 {
        return remainder / flexible as f32;
    }
    remainder * preferred / flexible_total
}

#[cfg(test)]
pub(super) fn resolve_grid_flexible_widths(
    declared: Vec<Option<f32>>,
    minimums: Vec<f32>,
    max_content: Vec<f32>,
    available: f32,
) -> Vec<f32> {
    let preferred = preferred_widths(&declared, &minimums, &max_content);
    if preferred.iter().sum::<f32>() > available {
        return enforce_minimum_widths(preferred, minimums, available);
    }
    flexible_distribution(declared, minimums, preferred, available)
}

fn declared_widths(
    rows: &[Vec<TableCell>],
    grid: &TableGrid,
    available: f32,
    inherited: &CssStyle,
) -> Vec<Option<f32>> {
    let mut widths = vec![None::<f32>; grid.columns];
    for (row_index, row) in rows.iter().enumerate() {
        for (cell_index, cell) in row.iter().enumerate() {
            let placement = grid.placement(row_index, cell_index);
            if placement.colspan != 1 {
                continue;
            }
            let style = table_cell_style(cell, row_index, inherited);
            let Some(outer) = declared_cell_outer_width(&style, available) else {
                continue;
            };
            let slot = &mut widths[placement.column];
            *slot = Some(slot.unwrap_or(0.0).max(outer));
        }
    }
    widths
}

fn declared_cell_outer_width(style: &CssStyle, available: f32) -> Option<f32> {
    let width = style.width.as_ref()?.resolve(available);
    (width.is_finite() && width > 0.0)
        .then(|| style.outer_width(width) - collapsed_horizontal_border(style))
}

fn collapsed_horizontal_border(style: &CssStyle) -> f32 {
    collapsed_border_width(style.border_left_width(), style)
        + collapsed_border_width(style.border_right_width(), style)
}
