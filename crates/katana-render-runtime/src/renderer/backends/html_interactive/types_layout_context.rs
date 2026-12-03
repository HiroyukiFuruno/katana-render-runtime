use super::{DetailsContext, UsedBorderBox};
use crate::renderer::backends::html_interactive::style::{BOX_EDGE_COUNT, CssStyle};

#[derive(Clone, Copy)]
pub(in crate::renderer::backends::html_interactive) struct LayoutContext<'a> {
    pub(in crate::renderer::backends::html_interactive) x: f32,
    pub(in crate::renderer::backends::html_interactive) y: f32,
    pub(in crate::renderer::backends::html_interactive) width: f32,
    pub(in crate::renderer::backends::html_interactive) percentage_padding_inline_size: f32,
    pub(in crate::renderer::backends::html_interactive) resolved_padding:
        Option<[f32; BOX_EDGE_COUNT]>,
    pub(in crate::renderer::backends::html_interactive) used_border_box: Option<&'a UsedBorderBox>,
    pub(in crate::renderer::backends::html_interactive) static_flow_offset: (f32, f32),
    pub(in crate::renderer::backends::html_interactive) style: &'a CssStyle,
    pub(in crate::renderer::backends::html_interactive) details: DetailsContext,
}

impl<'a> LayoutContext<'a> {
    pub(in crate::renderer::backends::html_interactive) fn new(
        x: f32,
        y: f32,
        width: f32,
        style: &'a CssStyle,
        details: DetailsContext,
    ) -> Self {
        Self {
            x,
            y,
            width,
            percentage_padding_inline_size: width,
            resolved_padding: None,
            used_border_box: None,
            static_flow_offset: (0.0, 0.0),
            style,
            details,
        }
    }

    pub(in crate::renderer::backends::html_interactive) fn with_used_border_box(
        mut self,
        used_border_box: &'a UsedBorderBox,
    ) -> Self {
        self.used_border_box = Some(used_border_box);
        self
    }

    pub(in crate::renderer::backends::html_interactive) fn with_static_flow_offset(
        mut self,
        x: f32,
        y: f32,
    ) -> Self {
        self.static_flow_offset.0 += x;
        self.static_flow_offset.1 += y;
        self
    }

    pub(in crate::renderer::backends::html_interactive) fn with_resolved_padding(
        mut self,
        padding: [f32; BOX_EDGE_COUNT],
    ) -> Self {
        self.resolved_padding = Some(padding);
        self
    }

    pub(in crate::renderer::backends::html_interactive) fn with_percentage_padding_inline_size(
        mut self,
        inline_size: f32,
    ) -> Self {
        self.percentage_padding_inline_size = inline_size;
        self
    }
}
