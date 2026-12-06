#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub(in crate::renderer::backends::html_interactive) enum CssClear {
    #[default]
    None,
    Left,
    Right,
    Both,
}
