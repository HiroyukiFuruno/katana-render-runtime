use super::style::CssWritingMode;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct ColumnItem {
    pub(super) inline_start: f32,
    pub(super) inline_size: f32,
    pub(super) column: usize,
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Column {
    block_start: f32,
    block_size: f32,
}

pub(super) struct VerticalColumns {
    inline_limit: f32,
    inline_end: f32,
    max_inline_end: f32,
    column_start: f32,
    column_size: f32,
    columns: Vec<Column>,
}

impl VerticalColumns {
    pub(super) fn new(inline_limit: f32) -> Self {
        Self {
            inline_limit,
            inline_end: 0.0,
            max_inline_end: 0.0,
            column_start: 0.0,
            column_size: 0.0,
            columns: Vec::new(),
        }
    }

    pub(super) fn place(&mut self, inline_size: f32, block_size: f32) -> ColumnItem {
        let item = ColumnItem {
            inline_start: self.inline_end,
            inline_size,
            column: self.columns.len(),
        };
        self.inline_end += inline_size;
        self.max_inline_end = self.max_inline_end.max(self.inline_end);
        self.column_size = self.column_size.max(block_size);
        item
    }

    pub(super) fn wrap_before(&mut self, inline_size: f32) {
        if self.inline_end > 0.0 && self.inline_end + inline_size > self.inline_limit {
            self.finish_column(0.0);
        }
    }

    pub(super) fn finish_column(&mut self, minimum_width: f32) {
        let block_size = self.column_size.max(minimum_width);
        self.columns.push(Column {
            block_start: self.column_start,
            block_size,
        });
        self.column_start += block_size;
        self.column_size = 0.0;
        self.inline_end = 0.0;
    }

    pub(super) fn advance_block(&mut self, margin: f32) {
        self.column_start += margin;
    }

    pub(super) fn block_size(&self) -> f32 {
        self.column_start + self.column_size
    }

    pub(super) fn inline_size(&self) -> f32 {
        self.max_inline_end
    }

    pub(super) fn column_center(&self, item: ColumnItem, width: f32, mode: CssWritingMode) -> f32 {
        let center = self.columns.get(item.column).map_or_else(
            || self.column_start + self.column_size / 2.0,
            |column| column.block_start + column.block_size / 2.0,
        );
        if mode == CssWritingMode::VerticalRl {
            width - center
        } else {
            center
        }
    }
}
