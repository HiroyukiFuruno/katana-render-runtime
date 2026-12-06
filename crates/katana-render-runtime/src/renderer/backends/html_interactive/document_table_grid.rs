use super::TableCell;

const MAX_COLSPAN: usize = 1000;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) struct TablePlacement {
    pub(in crate::renderer::backends::html_interactive) row: usize,
    pub(in crate::renderer::backends::html_interactive) column: usize,
    pub(in crate::renderer::backends::html_interactive) rowspan: usize,
    pub(in crate::renderer::backends::html_interactive) colspan: usize,
}

#[derive(Debug, Clone)]
pub(in crate::renderer::backends::html_interactive) struct TableGrid {
    placements: Vec<Vec<TablePlacement>>,
    pub(in crate::renderer::backends::html_interactive) columns: usize,
}

impl TableGrid {
    pub(in crate::renderer::backends::html_interactive) fn from_rows(
        rows: &[Vec<TableCell>],
    ) -> Self {
        let mut placements = vec![Vec::new(); rows.len()];
        let mut occupied = Vec::new();
        let mut columns = 0;
        for (row_index, row) in rows.iter().enumerate() {
            let mut column = 0;
            let mut row_placements = Vec::with_capacity(row.len());
            for cell in row {
                let rowspan = attribute_number(cell, "rowspan").clamp(1, rows.len() - row_index);
                let colspan = attribute_number(cell, "colspan").clamp(1, MAX_COLSPAN);
                column = reserve_columns(&mut occupied, column, row_index, rowspan, colspan);
                row_placements.push(TablePlacement {
                    row: row_index,
                    column,
                    rowspan,
                    colspan,
                });
                column += colspan;
                columns = columns.max(column);
            }
            placements[row_index] = row_placements;
        }
        Self {
            placements,
            columns: columns.max(1),
        }
    }

    pub(in crate::renderer::backends::html_interactive) fn placement(
        &self,
        row: usize,
        cell: usize,
    ) -> TablePlacement {
        self.placements[row][cell]
    }

    pub(in crate::renderer::backends::html_interactive) fn row_count(&self) -> usize {
        self.placements.len()
    }

    pub(in crate::renderer::backends::html_interactive) fn has_spans(&self) -> bool {
        self.placements
            .iter()
            .flatten()
            .any(|cell| cell.rowspan > 1 || cell.colspan > 1)
    }
}

fn reserve_columns(
    occupied: &mut Vec<usize>,
    mut column: usize,
    row: usize,
    rowspan: usize,
    colspan: usize,
) -> usize {
    while occupied.get(column).copied().unwrap_or(0) > row {
        column += 1;
    }
    let end = column + colspan;
    if occupied.len() < end {
        occupied.resize(end, 0);
    }
    for slot in &mut occupied[column..end] {
        *slot = (*slot).max(row + rowspan);
    }
    column
}

fn attribute_number(cell: &TableCell, name: &str) -> usize {
    cell.attributes
        .iter()
        .find(|(key, _)| key.eq_ignore_ascii_case(name))
        .and_then(|(_, value)| value.trim().parse::<usize>().ok())
        .unwrap_or(1)
}

#[cfg(test)]
mod tests {
    use super::{TableCell, TableGrid};

    fn cell(attributes: &[(&str, &str)]) -> TableCell {
        TableCell {
            tag: "td".to_string(),
            attributes: attributes
                .iter()
                .map(|(key, value)| ((*key).to_string(), (*value).to_string()))
                .collect(),
            row_attributes: Vec::new(),
            row_group_tag: None,
            row_group_attributes: Vec::new(),
            element_ids: None,
            children: Vec::new(),
        }
    }

    #[test]
    fn grid_places_following_row_around_rowspan_and_expands_colspan() {
        let rows = vec![
            vec![cell(&[("rowspan", "2")]), cell(&[]), cell(&[])],
            vec![cell(&[("colspan", "2")])],
        ];
        let grid = TableGrid::from_rows(&rows);
        assert_eq!(grid.columns, 3);
        assert_eq!(grid.placement(0, 0).column, 0);
        assert_eq!(grid.placement(0, 0).rowspan, 2);
        assert_eq!(grid.placement(1, 0).column, 1);
        assert_eq!(grid.placement(1, 0).colspan, 2);
    }
}
