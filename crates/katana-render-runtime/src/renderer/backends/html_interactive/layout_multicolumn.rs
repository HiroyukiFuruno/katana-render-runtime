use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::CssStyle;
use super::super::types::{DetailsContext, LayoutContext};

const MIN_COLUMN_WIDTH: f32 = 1.0;

type ColumnMeasurement<'a> = dyn FnMut(
        &HtmlLayoutRenderer,
        &HtmlDocumentNode,
        f32,
        &CssStyle,
        DetailsContext,
    ) -> Result<f32, String>
    + 'a;

struct MulticolumnPaintContext<'a> {
    origin: (f32, f32),
    geometry: (usize, f32, f32, f32),
    style: &'a CssStyle,
    details: DetailsContext,
}

struct ColumnBreakContext {
    column: usize,
    count: usize,
    current_y: f32,
    origin_y: f32,
    item_height: f32,
    column_height: f32,
}

impl HtmlLayoutRenderer {
    pub(super) fn render_multicolumn_children(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &super::helpers::ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
    ) -> Result<f32, String> {
        let mut measure = |renderer: &HtmlLayoutRenderer,
                           child: &HtmlDocumentNode,
                           width: f32,
                           style: &CssStyle,
                           details: DetailsContext| {
            renderer.measure_flow_node_height(child, width, style, details)
        };
        self.render_multicolumn_children_with_measurement(
            children,
            geometry,
            style,
            details,
            &mut measure,
        )
    }

    fn render_multicolumn_children_with_measurement(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &super::helpers::ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
        measure: &mut ColumnMeasurement<'_>,
    ) -> Result<f32, String> {
        let (count, gap, width) = column_geometry(style, geometry.inner_width);
        let items = flow_items(children);
        let heights = items
            .iter()
            .map(|child| measure(self, child, width, style, details))
            .collect::<Result<Vec<_>, _>>()?;
        let inner_start = geometry.start + style.border_top_width() + style.padding_top;
        let column_height = balanced_column_height(heights.iter().sum(), count);
        let context = MulticolumnPaintContext {
            origin: (geometry.inner_x, inner_start),
            geometry: (count, gap, width, column_height),
            style,
            details,
        };
        self.paint_multicolumn_items(&items, &heights, &context);
        Ok(inner_start + style.min_height.max(column_height))
    }

    fn paint_multicolumn_items(
        &mut self,
        items: &[&HtmlDocumentNode],
        heights: &[f32],
        context: &MulticolumnPaintContext<'_>,
    ) {
        let (_, origin_y) = context.origin;
        let mut column = 0usize;
        let mut current_y = origin_y;
        for (child, measured_height) in items.iter().zip(heights) {
            (column, current_y) =
                self.paint_multicolumn_item(child, *measured_height, (column, current_y), context);
        }
    }

    fn paint_multicolumn_item(
        &mut self,
        child: &HtmlDocumentNode,
        measured_height: f32,
        position: (usize, f32),
        context: &MulticolumnPaintContext<'_>,
    ) -> (usize, f32) {
        let (column, mut current_y, x) =
            positioned_multicolumn_item(measured_height, position, context);
        let (_, _, width, _) = context.geometry;
        current_y = self.render_flow_node(
            child,
            LayoutContext::new(x, current_y, width, context.style, context.details),
            None,
        );
        (column, current_y)
    }
}

fn positioned_multicolumn_item(
    measured_height: f32,
    position: (usize, f32),
    context: &MulticolumnPaintContext<'_>,
) -> (usize, f32, f32) {
    let (mut column, mut current_y) = position;
    let (origin_x, origin_y) = context.origin;
    let (count, gap, width, column_height) = context.geometry;
    let break_context = ColumnBreakContext {
        column,
        count,
        current_y,
        origin_y,
        item_height: measured_height,
        column_height,
    };
    if should_break_column(&break_context) {
        column += 1;
        current_y = origin_y;
    }
    let x = origin_x + column as f32 * (width + gap);
    (column, current_y, x)
}

fn column_geometry(style: &CssStyle, available_width: f32) -> (usize, f32, f32) {
    let width_count = style.column_width.map(|width| {
        ((available_width + style.column_gap) / (width + style.column_gap)).floor() as usize
    });
    let count = style
        .column_count
        .unwrap_or_else(|| width_count.unwrap_or(1))
        .min(width_count.unwrap_or(usize::MAX))
        .max(1);
    let gap = style.column_gap.max(0.0);
    let width = ((available_width - gap * count.saturating_sub(1) as f32) / count as f32)
        .max(MIN_COLUMN_WIDTH);
    (count, gap, width)
}

fn flow_items(children: &[HtmlDocumentNode]) -> Vec<&HtmlDocumentNode> {
    children
        .iter()
        .filter(|child| !matches!(child, HtmlDocumentNode::Text(text) if text.trim().is_empty()))
        .collect()
}

fn balanced_column_height(total: f32, count: usize) -> f32 {
    (total / count as f32).ceil().max(MIN_COLUMN_WIDTH)
}

fn should_break_column(context: &ColumnBreakContext) -> bool {
    context.column + 1 < context.count
        && context.current_y > context.origin_y
        && context.current_y - context.origin_y + context.item_height > context.column_height
}

#[cfg(test)]
#[path = "layout_multicolumn_tests.rs"]
mod measurement_tests;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn oversized_first_item_stays_in_the_first_column() {
        assert!(!should_break_column(&break_context(
            0, 2, 0.0, 300.0, 200.0
        )));
    }

    #[test]
    fn final_column_does_not_create_an_extra_column() {
        assert!(!should_break_column(&break_context(
            1, 2, 100.0, 100.0, 150.0
        )));
    }

    #[test]
    fn column_width_limits_count_and_distributes_gap() {
        let mut style = CssStyle::browser_default();
        style.apply("column-width", "100px");
        style.apply("column-gap", "20px");
        style.apply("column-count", "4");

        assert_eq!(column_geometry(&style, 320.0), (2, 20.0, 150.0));
    }

    #[test]
    fn invalid_negative_gap_uses_default_and_narrow_columns_keep_minimum_width() {
        let mut style = CssStyle::browser_default();
        style.apply("column-count", "3");
        style.apply("column-gap", "-10px");

        let (count, gap, width) = column_geometry(&style, 0.0);
        assert_eq!((count, gap), (3, 16.0));
        assert_eq!(width, MIN_COLUMN_WIDTH);
    }

    #[test]
    fn flow_items_ignores_only_whitespace_text_nodes() {
        let children = [
            HtmlDocumentNode::Text(" \n\t".to_owned()),
            HtmlDocumentNode::Text("content".to_owned()),
        ];

        assert_eq!(flow_items(&children).len(), 1);
        assert!(
            matches!(flow_items(&children)[0], HtmlDocumentNode::Text(text) if text == "content")
        );
    }

    fn break_context(
        column: usize,
        count: usize,
        current_y: f32,
        item_height: f32,
        column_height: f32,
    ) -> ColumnBreakContext {
        ColumnBreakContext {
            column,
            count,
            current_y,
            origin_y: 0.0,
            item_height,
            column_height,
        }
    }
}
