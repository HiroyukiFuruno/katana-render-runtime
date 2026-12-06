use super::super::layout_container::horizontal_box_geometry;
use super::super::style::{CssStyle, CssWritingMode};
use super::super::types::{
    ELEMENT_BOX_CORNER_COUNT, ElementBox, ElementPositioningContext, ElementRenderContext,
    LayoutContext, OverflowClip,
};
use super::HtmlLayoutRenderer;

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn start_element_box(
        &mut self,
        node_id: u64,
        positioning_context: ElementPositioningContext,
        participates_in_flow: bool,
        positioning_origin_node_id: Option<u64>,
    ) -> usize {
        let index = self.element_boxes.len();
        self.ownership.element_box_indices.insert(node_id, index);
        self.element_boxes.push(ElementBox {
            node_id,
            x: 0.0,
            y: 0.0,
            width: 0.0,
            height: 0.0,
            transformed_corners: [(0.0, 0.0); ELEMENT_BOX_CORNER_COUNT],
            positioning_context,
            positioning_origin_node_id,
            participates_in_flow,
            ancestor_node_ids: self.ancestor_node_ids(positioning_context),
            overflow_clips: Vec::new(),
            overflow_clip_axes: (false, false),
            padding_edge: OverflowClip::new(node_id, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
            inline_fragments: Vec::new(),
            static_flow_offset: (0.0, 0.0),
        });
        index
    }

    fn ancestor_node_ids(&self, positioning_context: ElementPositioningContext) -> Vec<u64> {
        match positioning_context {
            ElementPositioningContext::FixedContainingBlock { .. }
            | ElementPositioningContext::AbsoluteContainingBlock { .. } => {
                self.ownership.rendering_elements.clone()
            }
            ElementPositioningContext::InFlow | ElementPositioningContext::FixedViewport => {
                Vec::new()
            }
        }
    }

    pub(super) fn finish_element_box(
        &mut self,
        index: usize,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        bottom: f32,
    ) {
        let node_id = element.node_id;
        let (x, y, width, height) = self.element_border_box(index, element, layout, bottom);
        let overflow_clip_axes = self.element_overflow_clip_axes(node_id, layout.style);
        let element_box = &mut self.element_boxes[index];
        debug_assert_eq!(element_box.node_id, node_id);
        element_box.x = x;
        element_box.y = y;
        element_box.width = width;
        element_box.height = height;
        element_box.transformed_corners = ElementBox::rectangle_corners(x, y, width, height);
        element_box.overflow_clip_axes = overflow_clip_axes;
        element_box.padding_edge = padding_edge(node_id, x, y, width, height, layout.style)
            .with_active_axes(overflow_clip_axes);
        element_box.static_flow_offset = layout.static_flow_offset;
    }

    pub(in crate::renderer::backends::html_interactive) fn record_leaf_box_geometry(
        &mut self,
        node_id: u64,
        x: f32,
        y: f32,
        width: f32,
        height: f32,
    ) {
        let Some(index) = self.ownership.element_box_indices.get(&node_id) else {
            return;
        };
        let element_box = &mut self.element_boxes[*index];
        element_box.x = x;
        element_box.y = y;
        element_box.width = width;
        element_box.height = height;
    }

    fn element_border_box(
        &self,
        index: usize,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        bottom: f32,
    ) -> (f32, f32, f32, f32) {
        if let Some(used) = layout.used_border_box {
            return (used.x, used.y, used.width, used.height);
        }
        if let Some(geometry) = self.leaf_border_box(index, element) {
            return geometry;
        }
        let laid_out = &self.element_boxes[index];
        if layout.style.text_flow.writing_mode != CssWritingMode::HorizontalTb
            && laid_out.width > 0.0
        {
            return (laid_out.x, laid_out.y, laid_out.width, laid_out.height);
        }
        self.flow_border_box(layout, bottom)
    }

    fn leaf_border_box(
        &self,
        index: usize,
        element: ElementRenderContext<'_>,
    ) -> Option<(f32, f32, f32, f32)> {
        self.control_border_box(index, element)
            .or_else(|| self.button_border_box(element))
    }

    fn control_border_box(
        &self,
        index: usize,
        element: ElementRenderContext<'_>,
    ) -> Option<(f32, f32, f32, f32)> {
        matches!(element.tag, "input" | "select").then(|| {
            let element_box = &self.element_boxes[index];
            (
                element_box.x,
                element_box.y,
                element_box.width,
                element_box.height,
            )
        })
    }

    fn button_border_box(&self, element: ElementRenderContext<'_>) -> Option<(f32, f32, f32, f32)> {
        /* WHY: ボタン描画が最後に登録する実矩形を再利用し、文字幅を二重に測定しない。 */
        let target = self.hit_targets.last()?;
        (element.tag == "button" && target.node_id == element.node_id).then_some((
            target.x,
            target.y,
            target.width,
            target.height,
        ))
    }

    fn flow_border_box(&self, layout: LayoutContext<'_>, bottom: f32) -> (f32, f32, f32, f32) {
        let (x, width) = horizontal_box_geometry(layout.x, layout.width, layout.style);
        let y = layout.y + layout.style.margin_top;
        let height = (bottom - y - layout.style.margin_bottom).max(0.0);
        (x, y, width, height)
    }
}

pub(in crate::renderer::backends::html_interactive) fn padding_edge(
    node_id: u64,
    x: f32,
    y: f32,
    width: f32,
    height: f32,
    style: &CssStyle,
) -> OverflowClip {
    let padding_x = x + style.border_left_width();
    let padding_y = y + style.border_top_width();
    let padding_width = (width - style.border_left_width() - style.border_right_width()).max(0.0);
    let padding_height = (height - style.border_top_width() - style.border_bottom_width()).max(0.0);
    OverflowClip::new(
        node_id,
        padding_x,
        padding_y,
        padding_width,
        padding_height,
        0.0,
        0.0,
    )
    .with_corner_radii(style.resolved_inner_border_radii(width, height))
}
