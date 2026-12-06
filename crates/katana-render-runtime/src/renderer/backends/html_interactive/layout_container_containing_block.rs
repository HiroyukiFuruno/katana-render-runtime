use super::{
    ContainerGeometry, ContainingBlock, CssPosition, CssStyle, DetailsContext, HtmlDocumentNode,
    HtmlLayoutRenderer, container_padding_box,
};
use crate::renderer::backends::html_interactive::types::UsedBorderBox;

impl HtmlLayoutRenderer {
    pub(super) fn used_container_containing_block(
        &self,
        used: &UsedBorderBox,
        style: &CssStyle,
    ) -> Option<ContainingBlock> {
        (style.position != CssPosition::Static || style.has_transform).then_some(ContainingBlock {
            owner_node_id: self.current_element_owner(),
            x: used.padding_x,
            y: used.padding_y,
            width: used.padding_width,
            height: used.padding_height,
            establishes_fixed_containing_block: style.has_transform,
        })
    }

    pub(super) fn resolve_container_containing_block(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
    ) -> Option<ContainingBlock> {
        if style.position == CssPosition::Static && !style.has_transform {
            return None;
        }
        let height = style
            .height
            .map(|height| style.outer_height(height))
            .or_else(|| self.take_premeasured_auto_container_height(geometry))
            .unwrap_or_else(|| {
                let measured =
                    self.measure_auto_container_height(children, geometry, style, details);
                self.accept_auto_container_height(measured, style)
            });
        Some(container_padding_box(
            self.current_element_owner(),
            geometry,
            height,
            style,
        ))
    }

    fn take_premeasured_auto_container_height(
        &mut self,
        geometry: &ContainerGeometry,
    ) -> Option<f32> {
        let owner_node_id = self.current_element_owner()?;
        let premeasured = self.premeasured_auto_container_heights.last_mut()?;
        (premeasured.owner_node_id == owner_node_id
            && premeasured.box_width.to_bits() == geometry.box_width.to_bits())
        .then(|| premeasured.height.take())
        .flatten()
    }
}
