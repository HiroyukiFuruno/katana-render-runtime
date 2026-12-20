//! Compatibility facade for the runtime assets owned by renderer crates.

pub use katana_render_drawio::markdown::runtime_assets::{
    DRAWIO_DOWNLOAD_URL, DRAWIO_JS_CHECKSUM, DRAWIO_JS_VERSION,
};
pub use katana_render_mathjax::markdown::mathjax_renderer::{
    MATHJAX_RUNTIME_CHECKSUM as MATHJAX_JS_CHECKSUM,
    MATHJAX_RUNTIME_DOWNLOAD_URL as MATHJAX_DOWNLOAD_URL,
    MATHJAX_RUNTIME_VERSION as MATHJAX_JS_VERSION,
};
pub use katana_render_mermaid::markdown::runtime_assets::{
    MERMAID_DOWNLOAD_URL, MERMAID_JS_CHECKSUM, MERMAID_JS_VERSION, MERMAID_ZENUML_DOWNLOAD_URL,
    MERMAID_ZENUML_JS_CHECKSUM, MERMAID_ZENUML_JS_VERSION, ZENUML_CORE_DOWNLOAD_URL,
    ZENUML_CORE_JS_CHECKSUM, ZENUML_CORE_JS_VERSION,
};
