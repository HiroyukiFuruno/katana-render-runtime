#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssFloat {
    #[default]
    None,
    Left,
    Right,
}
