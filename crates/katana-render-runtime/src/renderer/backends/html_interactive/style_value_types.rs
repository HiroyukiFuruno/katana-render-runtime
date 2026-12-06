#[derive(Debug, Clone, Copy, PartialEq)]
pub(in crate::renderer::backends::html_interactive) enum CssLength {
    Px(f32),
    Percent(f32),
}

impl Default for CssLength {
    fn default() -> Self {
        Self::Px(0.0)
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub(in crate::renderer::backends::html_interactive) enum CssGridTrack {
    Length(f32),
    Percent(f32),
    Fraction(f32),
    Auto,
    MinContent,
    MaxContent,
    MinMax {
        min: CssGridTrackBreadth,
        max: CssGridTrackBreadth,
    },
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub(in crate::renderer::backends::html_interactive) enum CssGridTrackBreadth {
    Length(f32),
    Percent(f32),
    Fraction(f32),
    Auto,
    MinContent,
    MaxContent,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssTextTransform {
    #[default]
    None,
    Uppercase,
    Lowercase,
    Capitalize,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssWhiteSpace {
    #[default]
    Normal,
    NoWrap,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssPosition {
    #[default]
    Static,
    Relative,
    Absolute,
    Fixed,
    Sticky,
}

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) struct CssTextWrapProvenance {
    pub(in crate::renderer::backends::html_interactive) has_unrepresented_white_space: bool,
    pub(in crate::renderer::backends::html_interactive) has_text_wrap_declaration: bool,
}

impl CssTextWrapProvenance {
    pub(in crate::renderer::backends::html_interactive) const fn supports_positioned_intrinsic_widths(
        self,
    ) -> bool {
        !self.has_unrepresented_white_space && !self.has_text_wrap_declaration
    }
}
