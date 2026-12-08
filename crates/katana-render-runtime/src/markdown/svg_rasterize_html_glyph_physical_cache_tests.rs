use super::*;
use crate::resource_bytes::ResourceBytes;
#[cfg(target_os = "macos")]
use std::path::Path;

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

#[test]
#[cfg(target_os = "macos")]
fn immutable_native_ttc_face_is_reused_by_the_physical_cache()
-> Result<(), Box<dyn std::error::Error>> {
    let path = Path::new("/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc").canonicalize()?;
    let mut database = resvg::usvg::fontdb::Database::new();
    database.load_font_file(&path)?;
    let face = database
        .faces()
        .find(|face| face.post_script_name.starts_with(".HiraKakuInterface-") && face.index != 0)
        .ok_or("native Hiragino interface face missing")?;
    let face_id = face.id;
    let index = face.index;
    let bytes = database
        .with_face_data(face_id, |bytes, _| bytes.to_vec())
        .ok_or("native TTC face bytes missing")?;
    let snapshot = ResourceBytes::font_snapshot(&path, |_| Some(Arc::new(bytes.clone())))?;
    assert!(snapshot.is_immutable_mapping());
    let rasterizer = HtmlGlyphRasterizer::new(&database);

    let first = rasterizer
        .cached_file_face(face_id, &path, index, Arc::clone(&snapshot))?
        .ok_or("native TTC face missing")?;
    let second = rasterizer
        .cached_file_face(face_id, &path, index, snapshot)?
        .ok_or("cached native TTC face missing")?;
    assert_eq!(first.as_skia().unique_id(), second.as_skia().unique_id());
    Ok(())
}
