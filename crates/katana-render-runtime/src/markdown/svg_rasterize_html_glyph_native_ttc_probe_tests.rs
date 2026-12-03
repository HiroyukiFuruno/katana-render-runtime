use super::super::face::physical_cache::native_ttc;
use super::HtmlGlyphRasterizer;
use resvg::usvg::fontdb::{Database, FaceInfo};
use skia_safe::{Font, Typeface};
use std::path::Path;

const FONT_SIZE: f32 = 16.0;

#[test]
fn native_ttc_rejects_invalid_index_name_and_bytes() {
    let path = Path::new("/nonexistent/krr-font.ttc");
    let bytes = crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES;
    assert!(native_ttc::typeface(path, 0, ".HiraKakuInterface-W3", bytes).is_none());
    assert!(native_ttc::typeface(path, 1, "HiraginoSans-W3", bytes).is_none());
    assert!(native_ttc::typeface(path, 1, ".HiraKakuInterface-W3", b"invalid").is_none());
}

#[test]
fn native_hiragino_ttc_probe_compares_registered_and_repacked_faces() -> Result<(), String> {
    let root = Path::new("/System/Library/Fonts");
    let mut database = Database::new();
    for name in ["ヒラギノ角ゴシック W3.ttc", "ヒラギノ角ゴシック W6.ttc"] {
        database
            .load_font_file(root.join(name))
            .map_err(|error| error.to_string())?;
    }
    let rasterizer = HtmlGlyphRasterizer::new(&database);
    for face in database
        .faces()
        .filter(|face| face.post_script_name.starts_with(".HiraKakuInterface-") && face.index != 0)
    {
        compare_native_face(&database, &rasterizer, face)?;
    }
    if !database
        .faces()
        .any(|face| face.post_script_name.starts_with(".HiraKakuInterface-") && face.index != 0)
    {
        return Err("Hiragino TTC did not supply a nonzero face".to_owned());
    }
    Ok(())
}

fn compare_native_face(
    database: &Database,
    rasterizer: &HtmlGlyphRasterizer<'_>,
    face: &FaceInfo,
) -> Result<(), String> {
    let (path, _) = rasterizer.face_file(face.id)?.ok_or("TTC path missing")?;
    let path = path.canonicalize().map_err(|error| error.to_string())?;
    let (bytes, index) = database
        .with_face_data(face.id, |bytes, index| (bytes.to_vec(), index))
        .ok_or("TTC entry missing")?;
    let native = native_ttc::typeface(&path, index, &face.post_script_name, &bytes)
        .ok_or("CoreText rejected the selected physical face")?;
    let old = super::super::ttc::repack_face(&bytes, index)?;
    let reference = skia_safe::FontMgr::default()
        .new_from_data(skia_safe::Data::new_with_owner(old), Some(0))
        .ok_or("repacked TTC face missing")?;
    assert!(
        same_glyphs(&reference, &native),
        "{}",
        face.post_script_name
    );
    assert!(native_ttc::typeface(&path, index, "wrong-name", &bytes).is_none());
    Ok(())
}

fn same_glyphs(reference: &Typeface, native: &Typeface) -> bool {
    if reference.count_glyphs() != native.count_glyphs()
        || reference.units_per_em() != native.units_per_em()
    {
        return false;
    }
    let before = Font::from_typeface(reference.clone(), FONT_SIZE);
    let after = Font::from_typeface(native.clone(), FONT_SIZE);
    let glyphs = before.str_to_glyphs_vec("日本語あア漢字 AV");
    if glyphs != after.str_to_glyphs_vec("日本語あア漢字 AV") {
        return false;
    }
    glyphs
        .iter()
        .all(|&glyph| before.get_path(glyph) == after.get_path(glyph))
}
