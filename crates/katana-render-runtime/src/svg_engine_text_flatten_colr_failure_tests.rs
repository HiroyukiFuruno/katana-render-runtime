use super::super::{colr_svg_writer, finish_colr_glyph};
use skrifa::{FontRef, GlyphId, MetadataProvider, color::PaintError};

const COLR_FONT: &[u8] =
    include_bytes!("../../../tests/fixtures/svg-engine/colr-public-fonts/colr_1.ttf");
const COLR_GLYPH: u32 = 9;

#[test]
fn colr_paint_error_declines_tree_after_real_glyph_lookup() -> Result<(), String> {
    let font = FontRef::new(COLR_FONT).map_err(|error| format!("invalid COLR fixture: {error}"))?;
    let glyph = GlyphId::new(COLR_GLYPH);
    if font.color_glyphs().get(glyph).is_none() {
        return Err("COLR fixture glyph missing".to_owned());
    }
    assert!(finish_colr_glyph(colr_svg_writer(), Err(PaintError::GlyphNotFound(glyph))).is_none());
    Ok(())
}
