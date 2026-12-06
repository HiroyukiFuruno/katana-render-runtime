use objc2_core_foundation::{CFRetained, CFString, CFType, CFURL};
use objc2_core_text::{CTFontDescriptor, kCTFontNameAttribute, kCTFontURLAttribute};
use std::path::PathBuf;

pub(super) fn descriptor_name(descriptor: &CTFontDescriptor) -> Option<String> {
    /* SAFETY: CoreTextの所有済み公開属性を取得し、型を検証する。 */
    name_from_attribute(unsafe { descriptor.attribute(kCTFontNameAttribute) })
}

pub(super) fn descriptor_path(descriptor: &CTFontDescriptor) -> Option<PathBuf> {
    /* SAFETY: CoreTextの所有済み公開属性を取得し、型を検証する。 */
    file_path_from_url_attribute(unsafe { descriptor.attribute(kCTFontURLAttribute) })
}

fn name_from_attribute(attribute: Option<CFRetained<CFType>>) -> Option<String> {
    Some(attribute?.downcast::<CFString>().ok()?.to_string())
}

pub(super) fn file_path_from_url_attribute(
    attribute: Option<CFRetained<CFType>>,
) -> Option<PathBuf> {
    attribute?.downcast::<CFURL>().ok()?.to_file_path()
}

#[cfg(test)]
mod tests {
    use super::{CFString, CFURL, name_from_attribute};

    #[test]
    fn coretext_descriptor_name_accepts_only_string_attributes() -> Result<(), String> {
        assert_eq!(name_from_attribute(None), None);
        assert_eq!(
            name_from_attribute(Some(CFString::from_str("Helvetica").into())).as_deref(),
            Some("Helvetica")
        );
        let url = CFURL::from_file_path("/font.ttf").ok_or("file URL missing")?;
        assert_eq!(name_from_attribute(Some(url.into())), None);
        Ok(())
    }
}
