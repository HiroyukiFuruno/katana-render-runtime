use objc2_core_foundation::{CFArray, CFRetained, CFString, CFURL};
use objc2_core_text::{
    CTFont, CTFontDescriptor, CTFontManagerCreateFontDescriptorsFromURL, kCTFontNameAttribute,
    kCTFontURLAttribute,
};
use rustybuzz::ttf_parser::{self, Face, Tag};
use skia_safe::Typeface;
use std::path::Path;

const TYPEFACE_SIZE: f64 = 16.0;
const NAME_TAG: [u8; 4] = *b"name";

pub(in crate::markdown::svg_rasterize::html_glyph) fn typeface(
    path: &Path,
    index: u32,
    name: &str,
    bytes: &[u8],
) -> Option<Typeface> {
    if index == 0 || !name.starts_with(".HiraKakuInterface-") {
        return None;
    }
    let face = Face::parse(bytes, index).ok()?;
    if face.raw_face().table(Tag::from_bytes(b"fvar")).is_some() {
        return None;
    }
    let name_table = face.raw_face().table(Tag::from_bytes(&NAME_TAG))?;
    if !unique_name_table(bytes, index, name_table)? {
        return None;
    }
    let font = font_from_url(path, name)?;
    if !matches_physical_font(&font, path, name)? {
        return None;
    }
    /* SAFETY: CoreTextが返した有効な参照を渡し、Skiaが保持する。 */
    let typeface = unsafe { Typeface::from_ct_font(CFRetained::as_ptr(&font).as_ptr().cast()) }?;
    let actual = typeface.copy_table_data(u32::from_be_bytes(NAME_TAG))?;
    (actual.as_bytes() == name_table
        && typeface.count_glyphs() == usize::from(face.number_of_glyphs())
        && typeface.units_per_em() == Some(i32::from(face.units_per_em())))
    .then_some(typeface)
}

fn unique_name_table(bytes: &[u8], index: u32, name: &[u8]) -> Option<bool> {
    for other in (0..ttf_parser::fonts_in_collection(bytes)?).filter(|&other| other != index) {
        let face = Face::parse(bytes, other).ok()?;
        if face.raw_face().table(Tag::from_bytes(&NAME_TAG))? == name {
            return Some(false);
        }
    }
    Some(true)
}

fn font_from_url(path: &Path, postscript_name: &str) -> Option<CFRetained<CTFont>> {
    let url = CFURL::from_file_path(path)?;
    /* SAFETY: 有効なファイルURLに対し、公開APIはCTFontDescriptorのみの配列を返す。 */
    let descriptors: CFRetained<CFArray<CTFontDescriptor>> =
        unsafe { CFRetained::cast_unchecked(CTFontManagerCreateFontDescriptorsFromURL(&url)?) };
    let matching = (0..descriptors.len())
        .filter_map(|index| descriptors.get(index))
        .filter(|item| descriptor_name(item).as_deref() == Some(postscript_name));
    let descriptor = unique_descriptor(matching)?;
    /* SAFETY: 配列の有効なdescriptorを用い、nullで変換を省略する。 */
    Some(unsafe { CTFont::with_font_descriptor(&descriptor, TYPEFACE_SIZE, std::ptr::null()) })
}

fn unique_descriptor<T>(mut matches: impl Iterator<Item = T>) -> Option<T> {
    let descriptor = matches.next()?;
    matches.next().is_none().then_some(descriptor)
}

fn descriptor_name(descriptor: &CTFontDescriptor) -> Option<String> {
    /* SAFETY: 公開名属性を取得し、CFStringへ型検査する。 */
    let name = unsafe { descriptor.attribute(kCTFontNameAttribute) }?;
    Some(name.downcast::<CFString>().ok()?.to_string())
}

fn matches_physical_font(font: &CTFont, path: &Path, name: &str) -> Option<bool> {
    /* SAFETY: 有効なCoreText fontから公開の名前とURL属性を取得する。 */
    let (descriptor, postscript) = unsafe { (font.font_descriptor(), font.post_script_name()) };
    /* SAFETY: 公開URL属性を取得し、CFURLへ型検査する。 */
    let url = unsafe { descriptor.attribute(kCTFontURLAttribute) }?
        .downcast::<CFURL>()
        .ok()?;
    Some(postscript.to_string() == name && url.to_file_path()?.canonicalize().ok()? == path)
}

#[cfg(test)]
mod tests {
    use super::unique_descriptor;

    #[test]
    fn descriptor_selection_rejects_absent_and_ambiguous_matches() {
        assert_eq!(unique_descriptor([].into_iter()), None::<u8>);
        assert_eq!(unique_descriptor([7].into_iter()), Some(7));
        assert_eq!(unique_descriptor([7, 8].into_iter()), None);
    }
}
