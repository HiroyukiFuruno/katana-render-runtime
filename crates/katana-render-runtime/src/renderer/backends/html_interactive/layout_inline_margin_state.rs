use super::super::super::super::super::html_document::HtmlDocumentNode;
use super::super::super::super::style::{CssFloat, CssPosition, CssStyle};
use taffy::prelude::Display;

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct BlockMargins {
    pub(super) top: f32,
    pub(super) bottom: f32,
    pub(super) collapses_through: bool,
}

#[derive(Default)]
pub(super) struct MarginCollapseState {
    positive: f32,
    negative: f32,
    collapsible: bool,
}

impl MarginCollapseState {
    pub(super) fn bottom(&self) -> f32 {
        self.positive + self.negative
    }

    pub(super) fn is_collapsible(&self) -> bool {
        self.collapsible
    }

    pub(super) fn overlap(&self, current: BlockMargins) -> f32 {
        let bottom = if current.collapses_through {
            current.bottom
        } else {
            0.0
        };
        let own = collapsed_margin(current.top, bottom);
        let collapsed =
            self.positive.max(current.top).max(bottom) + self.negative.min(current.top).min(bottom);
        self.bottom() + own - collapsed
    }

    pub(super) fn remember(&mut self, current: BlockMargins) {
        if !current.collapses_through {
            self.positive = current.bottom.max(0.0);
            self.negative = current.bottom.min(0.0);
        } else {
            self.add(current.top);
            self.add(current.bottom);
        }
        self.collapsible = true;
    }

    pub(super) fn reset(&mut self) {
        *self = Self::default();
    }

    fn add(&mut self, margin: f32) {
        self.positive = self.positive.max(margin);
        self.negative = self.negative.min(margin);
    }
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
    block_margins_with_through(children, &mut style, inline_size)
}

fn block_margins_with_through(
    children: &[HtmlDocumentNode],
    style: &mut CssStyle,
    inline_size: f32,
) -> Option<BlockMargins> {
    let through_margins = BlockMargins {
        top: style.margin_top,
        bottom: style.margin_bottom,
        collapses_through: true,
    };
    let collapses_through =
        super::super::super::super::layout_block_margin::collapse_empty_block_margins(
            style, children,
        );
    if collapses_through {
        Some(through_margins)
    } else {
        block_margins_for_style(children, style, inline_size)
    }
}

pub(super) fn block_margins_for_style(
    children: &[HtmlDocumentNode],
    style: &CssStyle,
    available_width: f32,
) -> Option<BlockMargins> {
    collapsible_block(style).then(|| margins_with_children(children, style, available_width))
}

#[cfg(test)]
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
        collapses_through: false,
    }
}

#[cfg(test)]
mod tests {
    use super::{BlockMargins, CssStyle, MarginCollapseState, block_margins_for_style};

    #[test]
    fn mixed_margin_chain_keeps_both_extrema_until_next_nonempty_block() {
        let mut state = MarginCollapseState::default();
        state.remember(BlockMargins {
            top: 0.0,
            bottom: 10.0,
            collapses_through: false,
        });
        let empty = BlockMargins {
            top: -5.0,
            bottom: 7.0,
            collapses_through: true,
        };
        assert_eq!(state.overlap(empty), 7.0);
        state.remember(empty);
        assert_eq!(state.bottom(), 5.0);
        let next = BlockMargins {
            top: 9.0,
            bottom: 0.0,
            collapses_through: false,
        };
        assert_eq!(state.overlap(next), 9.0);
    }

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
