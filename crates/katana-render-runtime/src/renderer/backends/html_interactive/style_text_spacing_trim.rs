#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssTextSpacingTrim {
    #[default]
    Normal,
    SpaceAll,
}
use super::CssStyle;
use crate::markdown::svg_rasterize::TextSpacingTrim;

impl CssStyle {
    pub(in crate::renderer::backends::html_interactive) fn shaping_trim(
        &self,
        include_following: bool,
    ) -> TextSpacingTrim {
        match (self.text_spacing_trim, self.inline_following_text) {
            (CssTextSpacingTrim::SpaceAll, _) => TextSpacingTrim::SpaceAll,
            (CssTextSpacingTrim::Normal, Some(character)) if include_following => {
                TextSpacingTrim::NormalWithFollowing(character)
            }
            (CssTextSpacingTrim::Normal, _) => TextSpacingTrim::Normal,
        }
    }
}
