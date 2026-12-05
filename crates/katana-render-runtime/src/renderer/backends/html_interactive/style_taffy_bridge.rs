use super::{CssBoxSizing, CssLength, CssPosition, CssStyle, CssTaffyLengthAuto};
use taffy::geometry::{Rect, Size};
use taffy::style::{BoxSizing, Dimension, LengthPercentage, LengthPercentageAuto, Position, Style};

const TOP: usize = 0;
const RIGHT: usize = 1;
const BOTTOM: usize = 2;
const LEFT: usize = 3;

impl CssStyle {
    pub(in crate::renderer::backends::html_interactive) fn taffy_positioning_style(&self) -> Style {
        Style {
            display: self.display,
            position: position(self.position),
            box_sizing: box_sizing(self.box_sizing),
            inset: self.taffy_inset(),
            size: self.taffy_size(),
            min_size: self.taffy_min_size(),
            max_size: self.taffy_max_size(),
            margin: self.taffy_margin(),
            padding: self.taffy_padding(),
            border: self.taffy_border(),
            ..Style::default()
        }
    }

    fn taffy_inset(&self) -> Rect<LengthPercentageAuto> {
        Rect {
            top: inset(self.taffy_box_overrides.inset[TOP], self.inset_top),
            right: inset(self.taffy_box_overrides.inset[RIGHT], self.inset_right),
            bottom: inset(self.taffy_box_overrides.inset[BOTTOM], self.inset_bottom),
            left: inset(self.taffy_box_overrides.inset[LEFT], self.inset_left),
        }
    }

    fn taffy_size(&self) -> Size<Dimension> {
        Size {
            width: dimension(self.width, self.width_min_content),
            height: block_dimension(self.taffy_box_overrides.block_size[0], self.height),
        }
    }

    fn taffy_min_size(&self) -> Size<LengthPercentageAuto> {
        Size {
            width: length_percentage_auto(self.min_width),
            height: block_length_percentage_auto(
                self.taffy_box_overrides.block_size[1],
                (!self.automatic_min_height).then_some(self.min_height),
            ),
        }
    }

    fn taffy_max_size(&self) -> Size<LengthPercentageAuto> {
        Size {
            width: length_percentage_auto(self.max_width),
            height: block_length_percentage_auto(
                self.taffy_box_overrides.block_size[2],
                self.max_height,
            ),
        }
    }

    pub(in crate::renderer::backends::html_interactive) fn taffy_margin(
        &self,
    ) -> Rect<LengthPercentageAuto> {
        Rect {
            top: margin(
                self.taffy_box_overrides.margin[TOP],
                self.margin_top,
                self.margin_top_auto,
            ),
            right: margin(
                self.taffy_box_overrides.margin[RIGHT],
                self.margin_right,
                self.margin_right_auto,
            ),
            bottom: margin(
                self.taffy_box_overrides.margin[BOTTOM],
                self.margin_bottom,
                self.margin_bottom_auto,
            ),
            left: margin(
                self.taffy_box_overrides.margin[LEFT],
                self.margin_left,
                self.margin_left_auto,
            ),
        }
    }

    pub(in crate::renderer::backends::html_interactive) fn taffy_padding(
        &self,
    ) -> Rect<LengthPercentage> {
        Rect {
            top: padding(self.taffy_box_overrides.padding[TOP], self.padding_top),
            right: padding(self.taffy_box_overrides.padding[RIGHT], self.padding_right),
            bottom: padding(
                self.taffy_box_overrides.padding[BOTTOM],
                self.padding_bottom,
            ),
            left: padding(self.taffy_box_overrides.padding[LEFT], self.padding_left),
        }
    }

    fn taffy_border(&self) -> Rect<LengthPercentage> {
        Rect {
            top: LengthPercentage::length(self.border_top_width()),
            right: LengthPercentage::length(self.border_right_width()),
            bottom: LengthPercentage::length(self.border_bottom_width()),
            left: LengthPercentage::length(self.border_left_width()),
        }
    }
}

fn position(value: CssPosition) -> Position {
    match value {
        CssPosition::Static => Position::Static,
        CssPosition::Relative => Position::Relative,
        CssPosition::Absolute => Position::Absolute,
        CssPosition::Fixed => Position::Fixed,
        CssPosition::Sticky => Position::Sticky,
    }
}

fn box_sizing(value: CssBoxSizing) -> BoxSizing {
    match value {
        CssBoxSizing::ContentBox => BoxSizing::ContentBox,
        CssBoxSizing::BorderBox => BoxSizing::BorderBox,
    }
}

fn dimension(value: Option<CssLength>, min_content: bool) -> Dimension {
    if min_content {
        Dimension::min_content()
    } else {
        match value {
            Some(CssLength::Px(value)) => Dimension::length(value),
            Some(CssLength::Percent(value)) => Dimension::percent(value),
            None => Dimension::auto(),
        }
    }
}

fn block_dimension(override_value: Option<CssLength>, fallback: Option<f32>) -> Dimension {
    match override_value {
        Some(CssLength::Percent(value)) => Dimension::percent(value),
        Some(CssLength::Px(value)) => Dimension::length(value),
        None => fallback.map_or_else(Dimension::auto, Dimension::length),
    }
}

fn length_percentage_auto(value: Option<CssLength>) -> LengthPercentageAuto {
    match value {
        Some(CssLength::Px(value)) => LengthPercentageAuto::length(value),
        Some(CssLength::Percent(value)) => LengthPercentageAuto::percent(value),
        None => LengthPercentageAuto::auto(),
    }
}

fn block_length_percentage_auto(
    override_value: Option<CssLength>,
    fallback: Option<f32>,
) -> LengthPercentageAuto {
    match override_value {
        Some(CssLength::Percent(value)) => LengthPercentageAuto::percent(value),
        Some(CssLength::Px(value)) => LengthPercentageAuto::length(value),
        None => fallback.map_or_else(LengthPercentageAuto::auto, LengthPercentageAuto::length),
    }
}

fn inset(value: Option<CssTaffyLengthAuto>, fallback: Option<f32>) -> LengthPercentageAuto {
    match value {
        Some(CssTaffyLengthAuto::Length(value)) => length_percentage_auto(Some(value)),
        Some(CssTaffyLengthAuto::Auto) => LengthPercentageAuto::auto(),
        None => fallback.map_or_else(LengthPercentageAuto::auto, LengthPercentageAuto::length),
    }
}

fn margin(
    value: Option<CssTaffyLengthAuto>,
    fallback: f32,
    fallback_auto: bool,
) -> LengthPercentageAuto {
    match value {
        Some(CssTaffyLengthAuto::Length(value)) => length_percentage_auto(Some(value)),
        Some(CssTaffyLengthAuto::Auto) => LengthPercentageAuto::auto(),
        None if fallback_auto => LengthPercentageAuto::auto(),
        None => LengthPercentageAuto::length(fallback),
    }
}

fn padding(value: Option<CssLength>, fallback: f32) -> LengthPercentage {
    match value {
        Some(CssLength::Px(value)) => LengthPercentage::length(value),
        Some(CssLength::Percent(value)) => LengthPercentage::percent(value),
        None => LengthPercentage::length(fallback),
    }
}

#[cfg(test)]
#[path = "style_taffy_bridge_tests.rs"]
mod tests;
