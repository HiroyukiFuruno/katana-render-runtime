use super::{COLR_GLYPH, FlattenDatabaseExt, TestResult, fixture_database, usvg};

use crate::svg_engine::truncated_outline_fixture;

#[test]
fn malformed_outline_is_rejected_by_flatten_database() -> TestResult<()> {
    let bytes =
        truncated_outline_fixture::truncated_outline_font().map_err(std::io::Error::other)?;
    let (database, face) = fixture_database(&bytes)?;
    let glyph = usvg::GlyphId(COLR_GLYPH);
    assert!(FlattenDatabaseExt::outline(database.as_ref(), face, glyph, &[]).is_none());
    Ok(())
}
