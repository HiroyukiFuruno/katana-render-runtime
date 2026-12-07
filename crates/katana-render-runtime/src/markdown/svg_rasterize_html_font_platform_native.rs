use super::{FontconfigFonts, PlatformFontStrategy};
#[cfg(target_os = "macos")]
use super::{INTERFACE_BOLD_WEIGHT, paint_family};
#[cfg(any(target_os = "macos", target_os = "ios"))]
use resvg::usvg::fontdb::Family;
#[cfg(target_os = "macos")]
use resvg::usvg::fontdb::{Database, FaceInfo, ID};
#[cfg(target_os = "macos")]
use std::ops::ControlFlow;
use std::{collections::BTreeSet, path::PathBuf};

#[cfg(target_os = "macos")]
const WEB_ASCENT_ADJUSTMENT: f32 = 0.15;

pub(super) struct NativeFonts;

impl PlatformFontStrategy for NativeFonts {
    #[cfg(windows)]
    fn compatible_named_family(&self, requested: &str) -> Option<&'static str> {
        requested
            .eq_ignore_ascii_case("Helvetica")
            .then_some("Arial")
    }

    #[cfg(target_os = "macos")]
    fn web_font_ascent(&self, family: &str, ascent: f32, descent: f32) -> f32 {
        /* WHY: BlinkのmacOS互換メトリクス（crbug.com/445830）。 */
        if matches!(family, "Times" | "Helvetica" | "Courier") {
            return ascent + ((ascent + descent) * WEB_ASCENT_ADJUSTMENT).round();
        }
        ascent
    }

    #[cfg(target_os = "macos")]
    fn paint_family(&self, face: &FaceInfo) -> Option<String> {
        paint_family::paint_family(face)
    }

    fn installed_paths(&self, families: &BTreeSet<&str>) -> BTreeSet<PathBuf> {
        let paths =
            self.with_temporary_font_objects(|| super::super::native_system_font_paths(families));
        if paths.is_empty() {
            FontconfigFonts.installed_paths(families)
        } else {
            paths
        }
    }

    #[cfg(target_os = "macos")]
    fn with_temporary_font_objects<T>(&self, operation: impl FnOnce() -> T) -> T {
        /* WHY: CLIや描画workerでもCoreTextの一時Objective-Cオブジェクトをフレーム終了時に解放する。 */
        objc2::rc::autoreleasepool(|_| operation())
    }

    #[cfg(target_os = "macos")]
    fn with_html_font_frame<T>(&self, operation: impl FnOnce() -> T) -> T {
        let _inventory = super::super::native_paths::FontInventoryScope::enter();
        self.with_temporary_font_objects(operation)
    }

    #[cfg(any(target_os = "macos", target_os = "ios"))]
    fn system_alias(&self) -> Family<'static> {
        Family::Name("System Font")
    }

    #[cfg(target_os = "macos")]
    fn html_sans_serif_family(&self) -> &'static str {
        /* WHY: macOSのHTML sans-serifはChromeの実選択に合わせる。 */
        "Helvetica"
    }

    #[cfg(target_os = "macos")]
    fn face_override(
        &self,
        database: &Database,
        family: &str,
        names: &[String],
        weight: u16,
        italic: bool,
    ) -> ControlFlow<Option<ID>> {
        use super::super::super::sources::{bold_alias_id, is_internal_family};

        if is_internal_family(family) || names.iter().any(|name| is_internal_family(name)) {
            return ControlFlow::Break(None);
        }
        let family = family.trim().to_ascii_lowercase();
        if weight == INTERFACE_BOLD_WEIGHT
            && !italic
            && matches!(
                family.as_str(),
                ".hiragino kaku gothic interface" | "hiragino kaku gothic interface"
            )
            && let Some(selected) = bold_alias_id(database)
        {
            return ControlFlow::Break(Some(selected));
        }
        ControlFlow::Continue(())
    }
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::{NativeFonts, PlatformFontStrategy};

    #[test]
    fn web_font_metrics_match_blink_legacy_mac_families() {
        let platform = NativeFonts;
        for family in ["Helvetica", "Times", "Courier"] {
            assert_eq!(platform.web_font_ascent(family, 9.0, 3.0), 11.0);
        }
        for family in ["Arial", "Times New Roman", "Courier New"] {
            assert_eq!(platform.web_font_ascent(family, 9.0, 3.0), 9.0);
        }
    }
}
