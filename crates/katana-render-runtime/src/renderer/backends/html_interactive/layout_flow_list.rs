use super::super::super::html_document::HtmlDocumentNode;
use super::super::constants::MIN_LAYOUT_WIDTH;
use super::super::layout::HtmlLayoutRenderer;
use super::super::layout_flow_measure::{
    automatic_row_min_width, item_style, leaf_style_for_flow, measured_widths,
};
use super::super::style::CssStyle;
use super::super::types::{DetailsContext, LayoutContext, UsedBorderBox};
use super::compute::layout_error;
use super::partition::FlowItem;
use taffy::prelude::TaffyTree;

#[path = "layout_flow_remeasure.rs"]
mod remeasure;

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn render_list_flow_children(
        &mut self,
        children: &[HtmlDocumentNode],
        layout: super::super::types::LayoutContext<'_>,
        available_height: Option<f32>,
        ordered: bool,
    ) -> Result<f32, String> {
        self.render_taffy_flow(children, layout, available_height, Some(ordered))
    }

    pub(super) fn measure_flow_item_height(
        &self,
        item: &HtmlDocumentNode,
        width: f32,
        layout: LayoutContext<'_>,
        style: &CssStyle,
        list_mode: bool,
    ) -> Result<f32, String> {
        self.measure_flow_node_height_with_layout(item, width, layout, list_mode)
            .map(|height| (height - style.margin_top - style.margin_bottom).max(0.0))
    }

    pub(super) fn build_flow_nodes(
        &mut self,
        tree: &mut TaffyTree<()>,
        items: &[&HtmlDocumentNode],
        width: f32,
        style: &CssStyle,
        details: DetailsContext,
        list_mode: bool,
    ) -> Result<Vec<taffy::tree::NodeId>, String> {
        let item_styles = items
            .iter()
            .map(|item| item_style(item, style, width, items.len()))
            .collect::<Vec<_>>();
        let widths = measured_widths(items, &item_styles, width, style);
        let layout = LayoutContext::new(0.0, 0.0, width, style, details);
        items
            .iter()
            .zip(item_styles)
            .zip(widths)
            .map(|((item, item_style), measure_width)| {
                self.build_flow_node(tree, item, item_style, measure_width, layout, list_mode)
            })
            .collect()
    }

    fn build_flow_node(
        &mut self,
        tree: &mut TaffyTree<()>,
        item: &HtmlDocumentNode,
        item_style: CssStyle,
        measure_width: f32,
        layout: LayoutContext<'_>,
        list_mode: bool,
    ) -> Result<taffy::tree::NodeId, String> {
        self.measure_flow_item_height(item, measure_width, layout, &item_style, list_mode)
            .and_then(|height| {
                let automatic_min_width =
                    automatic_row_min_width(item, &item_style, layout.style, layout.width);
                tree.new_leaf(leaf_style_for_flow(
                    item_style,
                    measure_width,
                    height,
                    layout.width,
                    layout.style,
                    automatic_min_width,
                ))
                .map_err(layout_error)
            })
    }

    pub(super) fn paint_flow_items(
        &mut self,
        tree: &TaffyTree<()>,
        nodes: &[taffy::tree::NodeId],
        items: &[FlowItem<'_>],
        layout_context: LayoutContext<'_>,
    ) -> f32 {
        let (x, y) = (layout_context.x, layout_context.y);
        let mut bottom = y;
        for (node, item) in nodes.iter().zip(items) {
            let layout = tree.unrounded_layout(*node);
            let used = flow_item_used_border_box(x, y, layout);
            let item_bottom = self.render_flow_node_with_list_marker(
                item.node,
                flow_item_layout_context(layout_context, layout, &used),
                Some(layout.size.height),
                item.marker,
            );
            bottom = bottom.max(item_bottom);
        }
        bottom
    }
}

fn flow_item_layout_context<'a>(
    layout_context: LayoutContext<'a>,
    layout: &taffy::tree::Layout,
    used: &'a UsedBorderBox,
) -> LayoutContext<'a> {
    LayoutContext::new(
        used.x,
        used.y,
        layout.size.width.max(MIN_LAYOUT_WIDTH),
        layout_context.style,
        layout_context.details,
    )
    .with_used_border_box(used)
    .with_static_flow_offset(
        layout_context.static_flow_offset.0,
        layout_context.static_flow_offset.1,
    )
    .with_resolved_padding([
        layout.padding.top,
        layout.padding.right,
        layout.padding.bottom,
        layout.padding.left,
    ])
}

fn flow_item_used_border_box(x: f32, y: f32, layout: &taffy::tree::Layout) -> UsedBorderBox {
    UsedBorderBox::from_taffy_edges(
        x + layout.location.x,
        y + layout.location.y,
        layout.size.width,
        layout.size.height,
        layout.padding,
        layout.border,
        layout.margin.bottom,
    )
}

#[derive(Clone, Copy)]
pub(in crate::renderer::backends::html_interactive) struct ListItemMarker {
    pub(in crate::renderer::backends::html_interactive) ordered: bool,
    pub(in crate::renderer::backends::html_interactive) index: usize,
}

impl ListItemMarker {
    pub(super) fn for_index(ordered_list: Option<bool>, zero_based_index: usize) -> Option<Self> {
        ordered_list.map(|ordered| Self {
            ordered,
            index: zero_based_index + 1,
        })
    }
}
