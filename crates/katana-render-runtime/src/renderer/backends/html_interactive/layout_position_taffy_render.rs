use super::super::layout::HtmlLayoutRenderer;
use super::super::layout_flow::ListItemMarker;
use super::super::style::CssStyle;
use super::super::types::{ElementRenderContext, LayoutContext};
use super::intrinsic::{self, PositionedIntrinsicWidths};
use super::intrinsic_geometry::{
    stretches_block_axis, supports_intrinsic_positioning, used_border_box_from_taffy,
    uses_static_block_position,
};
use super::taffy::{self, PositionedLeafLayout};

impl HtmlLayoutRenderer {
    pub(super) fn render_intrinsic_positioned_element(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
    ) -> Option<f32> {
        self.render_intrinsic_positioned_element_with_marker(element, layout, style, None)
    }

    pub(in crate::renderer::backends::html_interactive) fn render_intrinsic_positioned_list_item(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
        marker: ListItemMarker,
    ) -> Option<f32> {
        self.render_intrinsic_positioned_element_with_marker(element, layout, style, Some(marker))
    }

    fn render_intrinsic_positioned_element_with_marker(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
        marker: Option<ListItemMarker>,
    ) -> Option<f32> {
        let projected = self.positioned_intrinsic_layout(element, layout, style)?;
        let used = used_border_box_from_taffy(projected);
        let element_layout = LayoutContext::new(
            projected.x,
            projected.y,
            projected.width,
            style,
            layout.details,
        )
        .with_used_border_box(&used)
        .with_static_flow_offset(layout.static_flow_offset.0, layout.static_flow_offset.1);
        if let Some(marker) = marker {
            self.render_styled_list_item_element(element, element_layout, marker);
        } else {
            self.render_styled_element(element, element_layout);
        }
        Some(layout.y)
    }

    fn positioned_intrinsic_layout(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
    ) -> Option<PositionedLeafLayout> {
        let (mut taffy_style, intrinsic) = positioned_inputs(element, style)?;
        let containing = self.positioning_containing_block(style.position);
        if uses_static_block_position(style) {
            /* WHY: Taffy の単独ノードには元のフロー位置がないため、先に座標を渡す。 */
            taffy_style.inset.top = ::taffy::style_helpers::length(layout.y - containing.y);
        }
        let first = taffy::positioned_leaf_layout(taffy_style.clone(), containing, intrinsic)?;
        (style.height.is_some()
            || style.taffy_box_overrides.block_size[0].is_some()
            || stretches_block_axis(style))
        .then_some(first)
        .or_else(|| {
            self.positioned_auto_height_layout(
                element,
                layout,
                style,
                (taffy_style, intrinsic),
                containing,
                first,
            )
        })
    }

    fn positioned_auto_height_layout(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
        inputs: (::taffy::prelude::Style, PositionedIntrinsicWidths),
        containing: super::ContainingBlock,
        first: PositionedLeafLayout,
    ) -> Option<PositionedLeafLayout> {
        let provisional = used_border_box_from_taffy(first);
        let measured = self.auto_container_outer_height(
            element.children,
            LayoutContext::new(first.x, first.y, first.width, style, layout.details)
                .with_used_border_box(&provisional)
                .with_static_flow_offset(layout.static_flow_offset.0, layout.static_flow_offset.1),
            style,
        );
        let height = measured;
        taffy::positioned_leaf_layout_with_outer_height(
            inputs.0, first, containing, inputs.1, height,
        )
    }
}

fn positioned_inputs(
    element: ElementRenderContext<'_>,
    style: &CssStyle,
) -> Option<(::taffy::prelude::Style, PositionedIntrinsicWidths)> {
    if !supports_intrinsic_positioning(style) {
        return None;
    }
    Some((
        style.taffy_positioning_style(),
        intrinsic::positioned_intrinsic_widths(element.children, style)?,
    ))
}
