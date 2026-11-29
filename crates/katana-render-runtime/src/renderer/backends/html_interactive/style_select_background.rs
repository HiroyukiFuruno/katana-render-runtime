#[derive(Debug, Clone, Default)]
pub(in crate::renderer::backends::html_interactive) enum CssSelectBackground {
    #[default]
    Unspecified,
    Paintable(String),
    Transparent,
}
