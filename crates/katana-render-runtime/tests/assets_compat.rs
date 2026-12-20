#[path = "assets_compat/drawio_index.rs"]
mod drawio_index;
#[path = "assets_compat/zenuml_index.rs"]
mod zenuml_index;

#[test]
fn published_drawio_assets_match_the_runtime_asset_surface() {
    assert_eq!(
        katana_render_runtime_assets::DRAWIO_RUNTIME_BROTLI,
        katana_render_drawio_assets::DRAWIO_RUNTIME_BROTLI
    );
    assert_eq!(
        katana_render_runtime_assets::DRAWIO_ARISTA_RESOURCES_BROTLI,
        katana_render_drawio_assets::DRAWIO_ARISTA_RESOURCES_BROTLI
    );
    assert_eq!(
        katana_render_runtime_assets::DRAWIO_ARISTA_RESOURCES_INDEX,
        katana_render_drawio_assets::DRAWIO_ARISTA_RESOURCES_INDEX
    );
    assert_eq!(
        katana_render_runtime_assets::DRAWIO_ARISTA_RESOURCES_UNCOMPRESSED_LENGTH,
        katana_render_drawio_assets::DRAWIO_ARISTA_RESOURCES_UNCOMPRESSED_LENGTH
    );
}
