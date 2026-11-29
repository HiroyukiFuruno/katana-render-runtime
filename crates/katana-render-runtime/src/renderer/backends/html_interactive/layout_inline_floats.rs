use super::super::super::html_document::HtmlDocumentNode;
use super::super::constants::MIN_LAYOUT_WIDTH;
use super::super::style::{CssClear, CssFloat, CssPosition, CssStyle};
use super::measure::InlineMeasurement;
use super::state::InlineFlowState;

pub(in crate::renderer::backends::html_interactive) struct InlineFloat;

impl InlineFloat {
    pub(super) fn node_geometry(
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        available: f32,
    ) -> Option<(CssFloat, f32)> {
        let HtmlDocumentNode::Element {
            tag,
            attributes,
            children,
            ..
        } = node
        else {
            return None;
        };
        let mut style = CssStyle::from_element(tag, attributes, inherited);
        style.resolve_margin_against_inline_size(available);
        if style.float == CssFloat::None || style.display == taffy::style::Display::None {
            return None;
        }
        let available_box =
            (available - style.margin_left - style.margin_right).max(MIN_LAYOUT_WIDTH);
        let box_width = style.explicit_width(available_box).unwrap_or_else(|| {
            InlineMeasurement::content_box_width(children, &style, available_box)
        });
        let margin_width = box_width + style.margin_left + style.margin_right;
        Some((
            style.float,
            margin_width.min(available).max(MIN_LAYOUT_WIDTH),
        ))
    }

    pub(super) fn clearance_y(
        node: &HtmlDocumentNode,
        inherited: &CssStyle,
        inline: &InlineFlowState,
    ) -> Option<f32> {
        let HtmlDocumentNode::Element {
            tag, attributes, ..
        } = node
        else {
            return None;
        };
        let style = CssStyle::from_element(tag, attributes, inherited);
        if style.display == taffy::style::Display::None
            || matches!(style.position, CssPosition::Absolute | CssPosition::Fixed)
        {
            return None;
        }
        let clear = style.clear;
        (clear != CssClear::None)
            .then(|| inline.clearance_y(clear))
            .flatten()
    }
}

impl super::super::layout::HtmlLayoutRenderer {
    pub(super) fn render_floated_node(
        &mut self,
        node: &HtmlDocumentNode,
        side: CssFloat,
        float_width: f32,
        containing_inline_size: f32,
        float_y: f32,
        inherited: &CssStyle,
        details: super::super::types::DetailsContext,
        inline: &InlineFlowState,
    ) -> f32 {
        let x = match side {
            CssFloat::Right => inline.x + (inline.width - float_width).max(0.0),
            CssFloat::Left | CssFloat::None => inline.x,
        };
        self.render_node_with_percentage_padding_inline_size(
            node,
            x,
            float_y,
            float_width,
            containing_inline_size,
            inherited,
            details,
        )
    }
}
