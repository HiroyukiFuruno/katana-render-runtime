use super::CssLength;

pub(in crate::renderer::backends::html_interactive) const BOX_EDGE_COUNT: usize = 4;
pub(in crate::renderer::backends::html_interactive) const BLOCK_SIZE_PROPERTY_COUNT: usize = 3;

#[derive(Debug, Clone, Copy, PartialEq)]
pub(in crate::renderer::backends::html_interactive) enum CssTaffyLengthAuto {
    Length(CssLength),
    Auto,
}

#[derive(Debug, Clone, Default)]
pub(in crate::renderer::backends::html_interactive) struct CssTaffyBoxOverrides {
    pub(in crate::renderer::backends::html_interactive) block_size:
        [Option<CssLength>; BLOCK_SIZE_PROPERTY_COUNT],
    pub(in crate::renderer::backends::html_interactive) padding:
        [Option<CssLength>; BOX_EDGE_COUNT],
    pub(in crate::renderer::backends::html_interactive) margin:
        [Option<CssTaffyLengthAuto>; BOX_EDGE_COUNT],
    pub(in crate::renderer::backends::html_interactive) inset:
        [Option<CssTaffyLengthAuto>; BOX_EDGE_COUNT],
}
