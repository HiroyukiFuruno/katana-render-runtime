use katana_render_runtime::markdown::runtime_assets::{
    MERMAID_ZENUML_JS_VERSION, ZENUML_CORE_JS_VERSION,
};
use std::path::Path;

include!("../../src/markdown/generated/zenuml-runtime-assets-index.rs");

#[test]
fn zenuml_ranges_match_both_runtime_sources_in_order() -> Result<(), Box<dyn std::error::Error>> {
    let vendor = Path::new(env!("CARGO_MANIFEST_DIR")).join("vendor");
    let core = vendor
        .join("zenuml-core")
        .join(ZENUML_CORE_JS_VERSION)
        .join("zenuml.js");
    let plugin = vendor
        .join("mermaid-zenuml")
        .join(MERMAID_ZENUML_JS_VERSION)
        .join("mermaid-zenuml.min.js");
    let core_len = usize::try_from(core.metadata()?.len())?;
    let plugin_len = usize::try_from(plugin.metadata()?.len())?;
    assert_eq!(ZENUML_CORE_ASSET_OFFSET, 0);
    assert_eq!(ZENUML_CORE_ASSET_LENGTH, core_len);
    assert_eq!(MERMAID_ZENUML_ASSET_OFFSET, core_len);
    assert_eq!(MERMAID_ZENUML_ASSET_LENGTH, plugin_len);
    assert_eq!(
        ZENUML_RUNTIME_ASSETS_UNCOMPRESSED_LENGTH,
        core_len + plugin_len
    );
    Ok(())
}
