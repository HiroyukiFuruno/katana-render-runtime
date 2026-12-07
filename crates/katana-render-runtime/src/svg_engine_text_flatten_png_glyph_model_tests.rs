use super::{png_glyph_image, svg_document_glyph};
use crate::svg_engine::usvg::{GlyphId, Node, Options, Tree};
use skrifa::MetadataProvider;
use skrifa::bitmap::{BitmapData, BitmapGlyph};

#[path = "svg_engine_text_flatten_colr_failure_tests.rs"]
mod colr_failure_tests;

const CBDT_FONT: &[u8] = include_bytes!(
    "../../../tests/fixtures/svg-engine/upstream/resvg/tests/fonts/NotoColorEmojiCBDT.subset.ttf"
);
const SBIX_FONT: &[u8] = include_bytes!(
    "../../../tests/fixtures/svg-engine/upstream/resvg/tests/fonts/CFF-and-SBIX.otf"
);
const CBDT_CHARACTER: char = '😀';
const SBIX_CHARACTER: char = 'A';
const ZERO_DIMENSION: u32 = 0;

#[test]
fn svg_document_glyph_handles_single_and_missing_nodes() -> Result<(), String> {
    let tree = Tree::from_str(
        r#"<svg xmlns="http://www.w3.org/2000/svg"><path id="glyph7" d="M0 0h1v1z"/></svg>"#,
        &Options::default(),
    )
    .map_err(|error| error.to_string())?;
    assert!(matches!(
        svg_document_glyph(tree.clone(), GlyphId(7), true),
        Some(Node::Group(_))
    ));
    assert!(svg_document_glyph(tree, GlyphId(8), false).is_none());
    Ok(())
}

#[test]
fn cbdt_and_sbix_png_glyphs_reject_zero_dimensions() -> Result<(), String> {
    for (bytes, character) in [(CBDT_FONT, CBDT_CHARACTER), (SBIX_FONT, SBIX_CHARACTER)] {
        assert_png_glyph_zero_dimensions_rejected(bytes, character)?;
    }
    Ok(())
}

fn assert_png_glyph_zero_dimensions_rejected(bytes: &[u8], character: char) -> Result<(), String> {
    let face = rustybuzz::ttf_parser::Face::parse(bytes, 0)
        .map_err(|error| format!("bitmap fixture parse failed: {error:?}"))?;
    let glyph = face
        .glyph_index(character)
        .ok_or("bitmap fixture glyph missing")?;
    let glyph_id = crate::svg_engine::usvg::GlyphId(u32::from(glyph.0));
    let font = skrifa::FontRef::from_index(bytes, 0).map_err(|error| format!("{error:?}"))?;
    let bitmap = font
        .bitmap_strikes()
        .glyph_for_size(skrifa::prelude::Size::unscaled(), glyph_id.into())
        .ok_or("bitmap glyph missing")?;
    let BitmapData::Png(data) = &bitmap.data else {
        return Err("bitmap fixture glyph is not PNG data".to_owned());
    };
    assert_png_glyph_bounds(&bitmap, data)?;
    for (width, height) in [
        (ZERO_DIMENSION, bitmap.height),
        (bitmap.width, ZERO_DIMENSION),
    ] {
        let invalid = BitmapGlyph {
            width,
            height,
            ..bitmap.clone()
        };
        assert!(png_glyph_image(&invalid, data).is_none());
    }
    Ok(())
}

fn assert_png_glyph_bounds(bitmap: &BitmapGlyph<'_>, data: &[u8]) -> Result<(), String> {
    let image = png_glyph_image(bitmap, data).ok_or("valid bitmap image missing")?;
    assert!(image.is_bitmap_glyph);
    let bounds = image.abs_bounding_box;
    assert_eq!((bounds.x(), bounds.y()), (0.0, 0.0));
    assert_eq!(bounds.width(), bitmap.width as f32);
    assert_eq!(bounds.height(), bitmap.height as f32);
    Ok(())
}
