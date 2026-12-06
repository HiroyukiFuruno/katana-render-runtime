use super::super::super::super::super::html_document::HtmlDocumentNode;
use super::super::super::super::style::{CssFloat, CssPosition, CssStyle};
use taffy::prelude::Display;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct BlockMargins {
    pub(super) top: f32,
    pub(super) bottom: f32,
}

pub(super) fn block_margins(
    node: &HtmlDocumentNode,
    inherited: &CssStyle,
    inline_size: f32,
) -> Option<BlockMargins> {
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
    style.resolve_margin_against_inline_size(inline_size);
    block_margins_for_style(children, &style, inline_size)
}

pub(super) fn block_margins_for_style(
    children: &[HtmlDocumentNode],
    style: &CssStyle,
    available_width: f32,
) -> Option<BlockMargins> {
    collapsible_block(style).then(|| margins_with_children(children, style, available_width))
}

pub(super) fn collapsed_margin_overlap(previous_bottom: f32, current_top: f32) -> f32 {
    previous_bottom + current_top - collapsed_margin(previous_bottom, current_top)
}

pub(super) fn collapsed_margin(first: f32, second: f32) -> f32 {
    super::super::super::super::layout_block_margin::collapsed_margin(first, second)
}

pub(super) fn parent_allows_collapse(style: &CssStyle) -> bool {
    matches!(style.display, Display::Block | Display::FlowRoot)
}

fn collapsible_block(style: &CssStyle) -> bool {
    matches!(
        style.display,
        Display::Block | Display::FlowRoot | Display::Flex | Display::Grid
    ) && !style.inline_block
        && !matches!(style.position, CssPosition::Absolute | CssPosition::Fixed)
        && style.float == CssFloat::None
}

fn margins_with_children(
    children: &[HtmlDocumentNode],
    style: &CssStyle,
    available_width: f32,
) -> BlockMargins {
    let inline_size = super::super::super::super::layout_block_margin::collapse_inline_size(
        style,
        available_width,
    );
    BlockMargins {
        top: super::super::super::super::layout_block_margin::collapsed_margin(
            style.margin_top,
            super::super::super::super::layout_block_margin::leading_child_margin(
                children,
                style,
                inline_size,
            ),
        ),
        bottom: super::super::super::super::layout_block_margin::collapsed_margin(
            style.margin_bottom,
            super::super::super::super::layout_block_margin::trailing_child_margin(
                children,
                style,
                inline_size,
            ),
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::{CssStyle, block_margins_for_style};

    #[test]
    fn block_margin_candidates_depend_on_display_and_normal_flow() {
        for (declarations, expected) in [
            ("display:flow-root;margin:4px 0", Some(4.0)),
            ("display:grid;margin:4px 0", Some(4.0)),
            ("display:inline-flex;margin:4px 0", None),
            ("display:none;margin:4px 0", None),
            ("position:absolute;margin:4px 0", None),
            ("float:left;margin:4px 0", None),
        ] {
            let style = CssStyle::from_attributes(
                &[("style".into(), declarations.into())],
                &CssStyle::browser_default(),
            );
            let margins = block_margins_for_style(&[], &style, 220.0);
            assert_eq!(
                margins.map(|margin| margin.bottom),
                expected,
                "{declarations}"
            );
        }
    }
}
