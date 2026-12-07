use super::{COLR_GLYPH, FlattenDatabaseExt, TestResult, fixture_database, usvg};

use crate::svg_engine::truncated_outline_fixture;

#[test]
fn malformed_outline_is_rejected_by_flatten_database() -> TestResult<()> {
    let (database, face) = fixture_database(truncated_outline_fixture::FONT)?;
    let glyph = usvg::GlyphId(COLR_GLYPH);
    assert!(FlattenDatabaseExt::outline(database.as_ref(), face, glyph, &[]).is_none());
    Ok(())
}
