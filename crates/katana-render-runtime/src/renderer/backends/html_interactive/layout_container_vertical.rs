use super::super::layout_vertical_inline::VerticalInlinePlan;
use super::super::style::{CssLength, CssWritingMode};
use super::helpers::{container_flow_bottom, container_geometry};
use super::{CssStyle, HtmlDocumentNode, HtmlLayoutRenderer, LayoutContext};

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn render_container_with_list_markers(
        &mut self,
        children: &[HtmlDocumentNode],
        layout: LayoutContext<'_>,
        ordered_list: Option<bool>,
    ) -> f32 {
        if ordered_list.is_none()
            && let Some(bottom) = self.render_vertical_inline_container(children, layout)
        {
            return bottom;
        }
        self.render_flow_container(children, layout, ordered_list)
    }

    fn render_vertical_inline_container(
        &mut self,
        children: &[HtmlDocumentNode],
        layout: LayoutContext<'_>,
    ) -> Option<f32> {
        let style = layout.style;
        let mode = style.text_flow.writing_mode;
        if mode == CssWritingMode::HorizontalTb || !inline_children(children, style, self) {
            return None;
        }
        let available_height = layout
            .used_border_box
            .map(|used| used.content_height)
            .or_else(|| style.children_height())
            .unwrap_or(self.viewport_height);
        let plan = VerticalInlinePlan::new(children, style, available_height);
        let geometry = vertical_geometry(children, layout, &plan, self);
        Some(self.paint_vertical_container_plan(&plan, &geometry, layout))
    }

    fn paint_vertical_container_plan(
        &mut self,
        plan: &VerticalInlinePlan,
        geometry: &super::ContainerGeometry,
        layout: LayoutContext<'_>,
    ) -> f32 {
        let style = layout.style;
        let box_start = self.svg.len();
        let descendant_box_start = self.element_boxes.len();
        plan.paint(
            self,
            (geometry.inner_x, geometry.inner_y),
            geometry.inner_width,
            style.text_flow.writing_mode,
        );
        let bottom = geometry.inner_y + plan.height();
        let height = self.container_height_for_layout(bottom, geometry, layout);
        self.finish_container_paint(box_start, descendant_box_start, geometry, height, style);
        self.record_vertical_container_box(geometry, height);
        container_flow_bottom(geometry, height, layout)
    }

    fn record_vertical_container_box(&mut self, geometry: &super::ContainerGeometry, height: f32) {
        if let Some(node_id) = self.current_element_owner() {
            self.record_leaf_box_geometry(
                node_id,
                geometry.box_x,
                geometry.start,
                geometry.box_width,
                height,
            );
        }
    }
}

fn vertical_geometry(
    children: &[HtmlDocumentNode],
    layout: LayoutContext<'_>,
    plan: &VerticalInlinePlan,
    renderer: &HtmlLayoutRenderer,
) -> super::ContainerGeometry {
    if layout.style.width.is_some() || layout.used_border_box.is_some() {
        return renderer.container_geometry_for_layout(children, layout);
    }
    let mut style = layout.style.clone();
    style.width = Some(CssLength::Px(plan.width()));
    style.box_sizing = super::super::style::CssBoxSizing::ContentBox;
    container_geometry(layout.x, layout.y, layout.width, &style)
}

fn inline_children(
    nodes: &[HtmlDocumentNode],
    style: &CssStyle,
    renderer: &HtmlLayoutRenderer,
) -> bool {
    nodes.iter().all(|node| match node {
        HtmlDocumentNode::Text(_) => true,
        HtmlDocumentNode::Element { tag, .. } if tag == "br" => true,
        HtmlDocumentNode::Element {
            node_id,
            tag,
            attributes,
            children,
        } => {
            let child = CssStyle::from_element(tag, attributes, style);
            child.display == taffy::style::Display::None
                || (child.inline_block
                    && !child.inline_atomic
                    && !matches!(tag.as_str(), "a" | "label")
                    && !renderer.clickable_nodes.contains(node_id)
                    && super::super::document::attribute(attributes, "onclick").is_none()
                    && child.text_flow.writing_mode == style.text_flow.writing_mode
                    && inline_children(children, &child, renderer))
        }
    })
}
