use super::super::layout::HtmlLayoutRenderer;
use super::super::style::CssStyle;
use super::super::types::{ElementRenderContext, LayoutContext};
use super::intrinsic::{self, PositionedIntrinsicWidths};
use super::intrinsic_geometry::{
    stretches_block_axis, supports_intrinsic_positioning, used_border_box_from_taffy,
};
use super::taffy::{self, PositionedLeafLayout};

impl HtmlLayoutRenderer {
    pub(super) fn render_intrinsic_positioned_element(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
    ) -> Option<f32> {
        let projected = self.positioned_intrinsic_layout(element, layout, style)?;
        let used = used_border_box_from_taffy(projected);
        self.render_styled_element(
            element,
            LayoutContext::new(
                projected.x,
                projected.y,
                projected.width,
                style,
                layout.details,
            )
            .with_used_border_box(&used),
        );
        Some(layout.y)
    }

    fn positioned_intrinsic_layout(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
    ) -> Option<PositionedLeafLayout> {
        let (taffy_style, intrinsic) = positioned_inputs(element, style)?;
        let containing = self.positioning_containing_block(style.position);
        let first = taffy::positioned_leaf_layout(taffy_style.clone(), containing, intrinsic)?;
        (style.height.is_some()
            || style.taffy_box_overrides.block_size[0].is_some()
            || stretches_block_axis(style))
            .then_some(first)
            .or_else(|| {
                self.positioned_auto_height_layout(
                    element, layout, style, taffy_style, intrinsic, containing, first,
                )
            })
    }

    fn positioned_auto_height_layout(
        &mut self,
        element: ElementRenderContext<'_>,
        layout: LayoutContext<'_>,
        style: &CssStyle,
        taffy_style: ::taffy::prelude::Style,
        intrinsic: PositionedIntrinsicWidths,
        containing: super::ContainingBlock,
        first: PositionedLeafLayout,
    ) -> Option<PositionedLeafLayout> {
        let provisional = used_border_box_from_taffy(first);
        let measured = self.auto_container_outer_height(
            element.children,
            LayoutContext::new(first.x, first.y, first.width, style, layout.details)
                .with_used_border_box(&provisional),
            style,
        );
        let height = measured;
        taffy::positioned_leaf_layout_with_outer_height(
            taffy_style, first, containing, intrinsic, height,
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
