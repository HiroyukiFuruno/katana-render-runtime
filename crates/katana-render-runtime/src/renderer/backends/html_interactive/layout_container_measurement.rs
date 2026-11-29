use super::super::layout::PremeasuredAutoContainerHeight;
use super::{
    ContainerGeometry, CssStyle, DetailsContext, HtmlBrowserViewport, HtmlDocumentNode,
    HtmlLayoutRenderer, LayoutContext, Rc, container_geometry, container_height,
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
        let geometry = auto_height_geometry(children, layout, style);
        match layout.used_border_box {
            Some(used) => self.used_auto_container_outer_height(
                children,
                &geometry,
                style,
                layout.details,
                used,
            ),
            None => self.measured_auto_container_outer_height(
                children,
                &geometry,
                style,
                layout.details,
            ),
        }
    }

    fn measured_auto_container_outer_height(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
    ) -> f32 {
        self.accept_auto_container_height(
            self.measure_auto_container_height(children, geometry, style, details),
            style,
        )
    }

    fn used_auto_container_outer_height(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
        used: &UsedBorderBox,
    ) -> f32 {
        self.measure_auto_container_bottom(children, geometry, style, details)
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

fn auto_height_geometry(
    children: &[HtmlDocumentNode],
    layout: LayoutContext<'_>,
    style: &CssStyle,
) -> ContainerGeometry {
    layout.used_border_box.map_or_else(
        || {
            let width = inline_container_width(children, layout.width, style);
            container_geometry(layout.x, layout.y, width, style)
        },
        used_border_box_geometry,
    )
}
