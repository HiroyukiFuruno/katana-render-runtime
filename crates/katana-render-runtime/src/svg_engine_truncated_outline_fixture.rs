use skrifa::raw::TableProvider;

const COLR_FONT: &[u8] =
    include_bytes!("../../../tests/fixtures/svg-engine/colr-public-fonts/colr_1.ttf");
const COLR_GLYPH: u32 = 9;
const FLAGS_OFFSET: usize = 14;
const FLAG_BYTES: usize = 4;
const ORIGINAL_FLAGS: [u8; FLAG_BYTES] = [0x37, 0x11, 0x21, 0x11];

pub(super) fn truncated_outline_font() -> Result<Vec<u8>, String> {
    use rustybuzz::ttf_parser::{RawFace, Tag};

    let raw = RawFace::parse(COLR_FONT, 0).map_err(|error| format!("{error:?}"))?;
    let glyf = raw
        .table_records
        .into_iter()
        .find(|table| table.tag == Tag::from_bytes(b"glyf"))
        .ok_or("glyf table missing")?;
    let font = skrifa::FontRef::from_index(COLR_FONT, 0).map_err(|error| error.to_string())?;
    let offset = font
        .loca(None)
        .map_err(|error| error.to_string())?
        .get_raw(COLR_GLYPH as usize)
        .ok_or("glyph offset missing")?;
    let start = glyf.offset as usize + offset as usize + FLAGS_OFFSET;
    let mut bytes = COLR_FONT.to_vec();
    let flags = bytes
        .get_mut(start..start + FLAG_BYTES)
        .ok_or("glyph flags missing")?;
    assert_eq!(flags, &ORIGINAL_FLAGS);
    /* WHY: 長い座標を要求し、字形データの長さを超える読み込みを発生させる。 */
    flags.fill(0);
    Ok(bytes)
}
