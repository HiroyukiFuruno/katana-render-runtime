use crate::renderer::backends::html_document::HtmlDocumentNode;
use crate::renderer::backends::html_interactive::layout_vertical_inline::VerticalInlinePlan;
use crate::renderer::backends::html_interactive::style::{CssStyle, CssWritingMode};
use taffy::prelude::Display;

pub(super) fn vertical_plan_width(children: &[HtmlDocumentNode], style: &CssStyle) -> Option<f32> {
    if style.text_flow.writing_mode == CssWritingMode::HorizontalTb
        || !vertical_plan_children_supported(children, style)
    {
        return None;
    }
    let limit =
        definite_vertical_limit(style).or_else(|| nested_vertical_limit(children, style))?;
    Some(style.intrinsic_outer_width(VerticalInlinePlan::new(children, style, limit).width()))
}

#[cfg(test)]
pub(super) fn plan_width_for_test(
    children: &[HtmlDocumentNode],
    style: &CssStyle,
    limit: f32,
) -> f32 {
    VerticalInlinePlan::new(children, style, limit).width()
}

fn definite_vertical_limit(style: &CssStyle) -> Option<f32> {
    style.children_height().or_else(|| {
        style
            .max_height
            .map(|height| style.content_height(style.outer_height(height)))
    })
}

fn nested_vertical_limit(children: &[HtmlDocumentNode], style: &CssStyle) -> Option<f32> {
    let [
        HtmlDocumentNode::Element {
            tag,
            attributes,
            children,
            ..
        },
    ] = children
    else {
        return None;
    };
    let child_style = CssStyle::from_element(tag, attributes, style);
    definite_vertical_limit(&child_style).or_else(|| nested_vertical_limit(children, &child_style))
}

fn vertical_plan_children_supported(children: &[HtmlDocumentNode], inherited: &CssStyle) -> bool {
    children.iter().all(|node| match node {
        HtmlDocumentNode::Text(_) => true,
        HtmlDocumentNode::Element { tag, children, .. } if tag == "br" => {
            vertical_plan_children_supported(children, inherited)
        }
        HtmlDocumentNode::Element {
            tag,
            attributes,
            children,
            ..
        } => {
            let style = CssStyle::from_element(tag, attributes, inherited);
            let block = matches!(tag.as_str(), "p" | "h1" | "h2" | "h3" | "h4" | "h5" | "h6")
                && !style.inline_block
                && !style.inline_atomic
                && safe_block_style(&style);
            let plain_wrapper =
                matches!(tag.as_str(), "div" | "span") && safe_wrapper_style(&style);
            (block || plain_wrapper) && vertical_plan_children_supported(children, &style)
        }
    })
}

fn safe_block_style(style: &CssStyle) -> bool {
    style.display == Display::Block && style.opacity == 1.0 && style.has_plain_static_box()
}

fn safe_wrapper_style(style: &CssStyle) -> bool {
    safe_block_style(style)
        && (!style.inline_atomic || style.inline_block)
        && style.margin_top == 0.0
        && style.margin_right == 0.0
        && style.margin_bottom == 0.0
        && style.margin_left == 0.0
        && style.width.is_none()
        && style.min_width.is_none()
        && style.max_width.is_none()
        && style.opacity == 1.0
}
