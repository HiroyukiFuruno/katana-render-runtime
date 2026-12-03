use super::CssBorderStyle;

#[derive(Clone, Debug, PartialEq)]
pub(in crate::renderer::backends::html_interactive) struct CssOutline {
    pub(in crate::renderer::backends::html_interactive) width: f32,
    pub(in crate::renderer::backends::html_interactive) style: CssBorderStyle,
    pub(in crate::renderer::backends::html_interactive) style_explicit: bool,
    pub(in crate::renderer::backends::html_interactive) color: Option<String>,
    pub(in crate::renderer::backends::html_interactive) color_explicit: bool,
}
