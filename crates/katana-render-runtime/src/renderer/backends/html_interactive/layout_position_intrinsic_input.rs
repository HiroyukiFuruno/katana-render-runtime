use super::super::super::layout_inline::{remember_pending_space, take_pending_space};
use super::super::super::style::{CssStyle, CssWhiteSpace};
use super::PositionedIntrinsicWidths;

#[derive(Clone, Copy, Debug, Default)]
pub(super) struct InlineEdges {
    pub(super) leading_space: Option<f32>,
    pub(super) trailing_space: Option<f32>,
    pub(super) has_content: bool,
}

pub(super) struct PositionedIntrinsicContribution {
    pub(super) widths: PositionedIntrinsicWidths,
    pub(super) edges: InlineEdges,
}

#[derive(Default)]
pub(super) struct IntrinsicAggregate {
    min_content: f32,
    max_content: f32,
    inline_min: f32,
    inline_max: f32,
    leading_space: Option<f32>,
    pending_space: Option<f32>,
    has_inline_content: bool,
}

impl IntrinsicAggregate {
    pub(super) fn push_inline(
        &mut self,
        widths: PositionedIntrinsicWidths,
        edges: InlineEdges,
        style: &CssStyle,
    ) {
        if !edges.has_content {
            self.remember_space(edges.leading_space.or(edges.trailing_space));
            return;
        }
        if self.has_inline_content {
            if let Some(width) = take_pending_space(&mut self.pending_space).or(edges.leading_space)
            {
                self.push_space(width, style);
            }
        } else if self.leading_space.is_none() {
            self.leading_space = edges.leading_space;
        }
        self.inline_max += widths.max_content;
        self.inline_min = if style.white_space == CssWhiteSpace::NoWrap {
            self.inline_max
        } else {
            self.inline_min.max(widths.min_content)
        };
        self.has_inline_content = true;
        self.remember_space(edges.trailing_space);
    }

    pub(super) fn push_block(&mut self, widths: PositionedIntrinsicWidths) {
        self.min_content = self
            .min_content
            .max(self.inline_min)
            .max(widths.min_content);
        self.max_content = self
            .max_content
            .max(self.inline_max)
            .max(widths.max_content);
        self.inline_min = 0.0;
        self.inline_max = 0.0;
        self.leading_space = None;
        self.pending_space = None;
        self.has_inline_content = false;
    }

    pub(super) fn finish(self) -> PositionedIntrinsicContribution {
        PositionedIntrinsicContribution {
            widths: PositionedIntrinsicWidths {
                min_content: self.min_content.max(self.inline_min),
                max_content: self.max_content.max(self.inline_max),
            },
            edges: InlineEdges {
                leading_space: self.leading_space,
                trailing_space: self
                    .has_inline_content
                    .then_some(self.pending_space)
                    .flatten(),
                has_content: self.has_inline_content,
            },
        }
    }

    fn remember_space(&mut self, width: Option<f32>) {
        let Some(width) = width else {
            return;
        };
        if self.has_inline_content {
            remember_pending_space(&mut self.pending_space, true, || width);
        } else if self.leading_space.is_none() {
            self.leading_space = Some(width);
        }
    }

    fn push_space(&mut self, width: f32, style: &CssStyle) {
        self.inline_max += width;
        if style.white_space == CssWhiteSpace::NoWrap {
            self.inline_min = self.inline_max;
        }
    }
}
