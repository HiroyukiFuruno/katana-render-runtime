use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::CssStyle;
use super::super::types::{ElementRenderContext, LayoutContext};
use super::ListItemMarker;
use super::partition::FlowItem;
use taffy::prelude::TaffyTree;

impl HtmlLayoutRenderer {
    pub(super) fn paint_positioned_flow_items(
        &mut self,
        tree: &TaffyTree<()>,
        nodes: &[taffy::tree::NodeId],
        positioned: &[FlowItem<'_>],
        layout: LayoutContext<'_>,
    ) {
        for (node, item) in nodes.iter().zip(positioned) {
            self.paint_positioned_flow_item(item, tree.unrounded_layout(*node), layout);
        }
    }

    fn paint_positioned_flow_item(
        &mut self,
        item: &FlowItem<'_>,
        node_layout: &taffy::tree::Layout,
        layout: LayoutContext<'_>,
    ) {
        let item_layout = positioned_flow_item_layout(layout, node_layout);
        if let Some(marker) = item.marker {
            self.render_positioned_list_item(item.node, item_layout, marker);
        } else {
            self.render_node_with_layout_context(item.node, item_layout);
        }
    }

    fn render_positioned_list_item(
        &mut self,
        node: &HtmlDocumentNode,
        layout: LayoutContext<'_>,
        marker: ListItemMarker,
    ) {
        let Some((node_id, element, mut style)) = positioned_list_item_parts(node, layout) else {
            return;
        };
        let scope = self.begin_element_paint_scope(node_id, &style);
        if self
            .render_intrinsic_positioned_list_item(element, layout, &style, marker)
            .is_none()
        {
            self.render_legacy_positioned_list_item(element, layout, &mut style, marker);
        }
        self.finish_element_paint_scope(scope, node_id, &style);
    }

    fn render_legacy_positioned_list_item(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &mut CssStyle,
        marker: ListItemMarker,
    ) {
        let (x, y, width) = self.positioned_geometry(style, (layout.x, layout.y));
        self.render_styled_list_item_element(
            element,
            LayoutContext::new(x, y, width, style, layout.details)
                .with_static_flow_offset(layout.static_flow_offset.0, layout.static_flow_offset.1),
            marker,
        );
    }
}

fn positioned_flow_item_layout<'a>(
    layout: LayoutContext<'a>,
    node_layout: &taffy::tree::Layout,
) -> LayoutContext<'a> {
    LayoutContext::new(
        layout.x + node_layout.location.x,
        layout.y + node_layout.location.y,
        node_layout.size.width,
        layout.style,
        layout.details,
    )
    .with_static_flow_offset(layout.static_flow_offset.0, layout.static_flow_offset.1)
    .with_resolved_padding([
        node_layout.padding.top,
        node_layout.padding.right,
        node_layout.padding.bottom,
        node_layout.padding.left,
    ])
}

fn positioned_list_item_parts<'a>(
    node: &'a HtmlDocumentNode,
    layout: LayoutContext<'a>,
) -> Option<(u64, ElementRenderContext<'a>, CssStyle)> {
    let HtmlDocumentNode::Element {
        node_id,
        tag,
        attributes,
        children,
    } = node
    else {
        return None;
    };
    let element = ElementRenderContext {
        node_id: *node_id,
        tag,
        attributes,
        children,
    };
    let mut style = CssStyle::from_element(tag, attributes, layout.style);
    apply_flow_padding(&mut style, layout);
    style.resolve_text_line_height(children);
    Some((*node_id, element, style))
}

fn apply_flow_padding(style: &mut CssStyle, layout: LayoutContext<'_>) {
    if let Some(padding) = layout.resolved_padding {
        style.apply_resolved_padding(padding);
    } else {
        style.resolve_padding_against_inline_size(layout.percentage_padding_inline_size);
    }
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, HtmlDocumentNode, HtmlLayoutRenderer, LayoutContext, ListItemMarker};
    use crate::renderer::backends::html_browser::HtmlBrowserViewport;
    use crate::renderer::backends::html_interactive::types::DetailsContext;
    use std::collections::HashMap;

    #[test]
    fn positioned_list_padding_resolves_against_parent_and_rejects_text_as_item() {
        let style = CssStyle::browser_default();
        let viewport = HtmlBrowserViewport {
            width: 320,
            height: 240,
            device_scale_factor: 1.0,
        };
        let mut renderer = HtmlLayoutRenderer::new(viewport, 0.0, &HashMap::new(), None);
        let layout = LayoutContext::new(0.0, 0.0, 200.0, &style, DetailsContext::NONE);
        let marker = ListItemMarker {
            ordered: true,
            index: 1,
        };
        let text = HtmlDocumentNode::Text("not a list item".into());
        let original_svg = renderer.svg.clone();
        renderer.render_positioned_list_item(&text, layout, marker);
        assert_eq!(renderer.svg, original_svg);
        assert!(renderer.element_boxes.is_empty());
        let mut item_style =
            CssStyle::from_attributes(&[("style".into(), "padding:5%".into())], &style);
        super::apply_flow_padding(&mut item_style, layout);
        assert_eq!(item_style.padding_top, 10.0);
        assert_eq!(item_style.padding_left, 10.0);
    }
}
