use super::super::layout::PremeasuredAutoContainerHeight;
use super::{
    ContainerGeometry, ContainingBlock, CssPosition, CssStyle, DetailsContext, HtmlBrowserViewport,
    HtmlDocumentNode, HtmlLayoutRenderer, LayoutContext, Rc, container_geometry, container_height,
    inline_container_width, used_border_box_geometry,
};
use crate::renderer::backends::html_interactive::types::UsedBorderBox;

impl HtmlLayoutRenderer {
    pub(in crate::renderer::backends::html_interactive) fn auto_container_outer_height(
        &mut self,
        children: &[HtmlDocumentNode],
        layout: LayoutContext<'_>,
        style: &CssStyle,
    ) -> f32 {
        let geometry = layout.used_border_box.map_or_else(
            || {
                let width = inline_container_width(children, layout.width, style);
                container_geometry(layout.x, layout.y, width, style)
            },
            used_border_box_geometry,
        );
        let Some(used) = layout.used_border_box else {
            let measured = self.measure_auto_container_height(children, &geometry, style, layout.details);
            return self.accept_auto_container_height(measured, style);
        };
        self.measure_auto_container_bottom(children, &geometry, style, layout.details)
            .map_or_else(
                |error| {
                    self.layout_error = Some(error);
                    used.height
                },
                |bottom| {
                    let trailing_edge =
                        used.height - (used.content_y - used.y) - used.content_height;
                    bottom - geometry.start + trailing_edge
                },
            )
    }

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
        Some(ContainingBlock {
            owner_node_id: self.current_element_owner(),
            x: geometry.box_x,
            y: geometry.start,
            width: geometry.box_width,
            height,
            establishes_fixed_containing_block: style.has_transform,
        })
    }

    pub(in crate::renderer::backends::html_interactive) fn push_premeasured_auto_container_height(
        &mut self,
        owner_node_id: u64,
        children: &[HtmlDocumentNode],
        layout: LayoutContext<'_>,
        style: &CssStyle,
        height: f32,
    ) {
        let width = inline_container_width(children, layout.width, style);
        let geometry = container_geometry(layout.x, layout.y, width, style);
        self.premeasured_auto_container_heights
            .push(PremeasuredAutoContainerHeight {
                owner_node_id,
                box_width: geometry.box_width,
                height: Some(height),
            });
    }

    pub(in crate::renderer::backends::html_interactive) fn pop_premeasured_auto_container_height(
        &mut self,
        owner_node_id: u64,
    ) {
        let Some(premeasured) = self.premeasured_auto_container_heights.pop() else {
            self.layout_error = Some("missing sticky auto-height override".to_string());
            return;
        };
        if premeasured.owner_node_id != owner_node_id {
            self.layout_error = Some("mismatched sticky auto-height override".to_string());
        }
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

    pub(super) fn accept_auto_container_height(
        &mut self,
        measured: Result<f32, String>,
        style: &CssStyle,
    ) -> f32 {
        measured.unwrap_or_else(|error| {
            self.layout_error = Some(error);
            style.minimum_outer_height()
        })
    }

    pub(super) fn measure_auto_container_height(
        &self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
    ) -> Result<f32, String> {
        let bottom = self.measure_auto_container_bottom(children, geometry, style, details)?;
        Ok(container_height(bottom, geometry.start, style))
    }

    pub(super) fn measure_auto_container_bottom(
        &self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
    ) -> Result<f32, String> {
        let renderer = self.new_auto_measurement_renderer(geometry);
        self.render_children_for_auto_measurement(renderer, children, geometry, style, details)
    }

    pub(super) fn new_auto_measurement_renderer(&self, geometry: &ContainerGeometry) -> Self {
        let viewport = HtmlBrowserViewport {
            width: geometry.inner_width.ceil().max(1.0) as u32,
            height: 1,
            device_scale_factor: 1.0,
        };
        Self::new_with_measurement_cache(
            viewport,
            0.0,
            &self.input_values,
            self.focused_input,
            Rc::clone(&self.flow_measurements),
        )
    }

    pub(super) fn render_children_for_auto_measurement(
        &self,
        mut renderer: Self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
    ) -> Result<f32, String> {
        renderer
            .render_container_children_for_auto_measurement(children, geometry, style, details)
            .and_then(|bottom| renderer.ensure_layout_succeeded().map(|()| bottom))
    }
}
