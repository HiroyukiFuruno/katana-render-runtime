/// 配布容量をruntime crateから分離するDraw.io圧縮JavaScript。
pub static DRAWIO_RUNTIME_BROTLI: &[u8] = include_bytes!("../assets/drawio.min.js.br");

/// Arista image resources are kept in a separately loaded archive.
pub static DRAWIO_ARISTA_RESOURCES_BROTLI: &[u8] =
    include_bytes!("../assets/drawio-arista-resources.bin.br");

mod drawio_arista_resources_index {
    include!("drawio_arista_resources_index.rs");
}

pub use drawio_arista_resources_index::{
    DRAWIO_ARISTA_RESOURCES_INDEX, DRAWIO_ARISTA_RESOURCES_UNCOMPRESSED_LENGTH,
};
