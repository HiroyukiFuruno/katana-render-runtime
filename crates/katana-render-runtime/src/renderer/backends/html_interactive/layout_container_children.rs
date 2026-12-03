use super::super::super::html_document::HtmlDocumentNode;
use super::super::layout::HtmlLayoutRenderer;
use super::super::style::CssStyle;
use super::super::types::{DetailsContext, LayoutContext};
use super::helpers::ContainerGeometry;

pub(super) struct ChildFlowOptions<'a> {
    pub(super) style: &'a CssStyle,
    pub(super) details: DetailsContext,
    pub(super) available_height: Option<f32>,
    pub(super) ordered_list: Option<bool>,
    pub(super) static_flow_offset: (f32, f32),
}

impl HtmlLayoutRenderer {
    pub(super) fn render_container_children_for_auto_measurement(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        style: &CssStyle,
        details: DetailsContext,
    ) -> Result<f32, String> {
        let mut child_style = style.clone();
        child_style.percentage_height_basis = None;
        self.render_container_child_layout(
            children,
            geometry,
            &child_style,
            ChildFlowOptions {
                style: &child_style,
                details,
                available_height: None,
                ordered_list: None,
                static_flow_offset: (0.0, 0.0),
            },
        )
    }

    pub(super) fn render_container_child_layout(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        multicolumn_style: &CssStyle,
        options: ChildFlowOptions<'_>,
    ) -> Result<f32, String> {
        if options.ordered_list.is_none()
            && (multicolumn_style.column_count.is_some()
                || multicolumn_style.column_width.is_some())
        {
            self.render_multicolumn_children(children, geometry, multicolumn_style, options.details)
        } else {
            self.render_container_flow_children(children, geometry, options)
        }
    }

    fn render_container_flow_children(
        &mut self,
        children: &[HtmlDocumentNode],
        geometry: &ContainerGeometry,
        options: ChildFlowOptions<'_>,
    ) -> Result<f32, String> {
        let ChildFlowOptions {
            style,
            details,
            available_height,
            ordered_list,
            static_flow_offset,
        } = options;
        let layout = LayoutContext::new(
            geometry.inner_x,
            self.container_content_start(geometry),
            geometry.inner_width,
            style,
            details,
        )
        .with_static_flow_offset(static_flow_offset.0, static_flow_offset.1);
        match ordered_list {
            Some(ordered) => {
                self.render_list_flow_children(children, layout, available_height, ordered)
            }
            None => self.render_flow_children(children, layout, available_height),
        }
    }

    fn container_content_start(&self, geometry: &ContainerGeometry) -> f32 {
        let leading_margin = self
            .ownership
            .leading_child_margins
            .last()
            .copied()
            .unwrap_or(0.0);
        geometry.inner_y - leading_margin
    }
}
