use super::*;
use crate::resource_bytes::ResourceBytes;

#[test]
fn malformed_nonzero_collection_propagates_repacking_failure() {
    let database = resvg::usvg::fontdb::Database::new();
    let rasterizer = HtmlGlyphRasterizer::new(&database);
    let result =
        rasterizer.cached_backend_face("test-malformed-nonzero-collection".to_owned(), 1, || {
            (Data::new_copy(b"invalid TTC"), None)
        });
    assert!(
        result.is_err(),
        "malformed collection unexpectedly accepted"
    );
}

#[test]
fn removed_face_falls_back_to_owned_snapshot_bytes() -> Result<(), Box<dyn std::error::Error>> {
    let bytes = crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES;
    let directory = tempfile::tempdir()?;
    let path = directory.path().join("font.ttf");
    std::fs::write(&path, bytes)?;
    let snapshot = ResourceBytes::font_snapshot(&path, |_| Some(Arc::new(bytes.to_vec())))?;
    assert!(snapshot.is_immutable_mapping());
    let mut database = resvg::usvg::fontdb::Database::new();
    database.load_font_data(bytes.to_vec());
    let id = database.faces().next().ok_or("fixture face missing")?.id;
    database.remove_face(id);
    let rasterizer = HtmlGlyphRasterizer::new(&database);
    assert!(
        rasterizer
            .cached_file_face(id, &path, 0, snapshot)?
            .is_some()
    );
    Ok(())
}
