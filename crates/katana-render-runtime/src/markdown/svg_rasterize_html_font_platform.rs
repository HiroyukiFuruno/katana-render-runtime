use resvg::usvg::fontdb::{Database, FaceInfo, Family, ID};
#[cfg(not(target_os = "macos"))]
use resvg::usvg::fontdb::{Query, Style, Weight};
use std::{collections::BTreeSet, ops::ControlFlow, path::PathBuf};

#[path = "svg_rasterize_html_font_platform_fontconfig.rs"]
mod fontconfig;
#[cfg(target_os = "macos")]
#[path = "svg_rasterize_text_native_html_paint_family.rs"]
mod paint_family;
use fontconfig::FontconfigFonts;

/* WHY: CoreTextを先に使う場合も、JDKの書体照会に必要なAppKitを起動時に読み込む。 */
#[cfg(target_os = "macos")]
#[link(name = "AppKit", kind = "framework")]
unsafe extern "C" {}

#[cfg(target_os = "macos")]
pub(in crate::markdown::svg_rasterize) const INTERFACE_BOLD_WEIGHT: u16 = 700;

pub(in crate::markdown::svg_rasterize) trait PlatformFontStrategy {
    fn paint_family(&self, face: &FaceInfo) -> Option<String> {
        Some(face.families.first()?.0.clone())
    }

    fn installed_paths(&self, families: &BTreeSet<&str>) -> BTreeSet<PathBuf>;

    fn with_temporary_font_objects<T>(&self, operation: impl FnOnce() -> T) -> T {
        operation()
    }

    fn with_html_font_frame<T>(&self, operation: impl FnOnce() -> T) -> T {
        self.with_temporary_font_objects(operation)
    }

    fn installed_system_ui_family(&self) -> Option<&'static str> {
        None
    }

    fn cjk_fallback_family(&self) -> Option<&'static str> {
        None
    }

    #[cfg(not(target_os = "macos"))]
    fn cjk_fallback_face(
        &self,
        database: &Database,
        character: char,
        weight: u16,
        style: Style,
    ) -> Option<ID> {
        if !super::super::request::is_cjk_character(character) {
            return None;
        }
        let family = self.cjk_fallback_family()?;
        database.query(&Query {
            families: &[Family::Name(family)],
            weight: Weight(weight),
            style,
            ..Query::default()
        })
    }

    fn system_alias(&self) -> Family<'static> {
        Family::SansSerif
    }

    fn html_sans_serif_family(&self) -> &'static str {
        "Arial"
    }

    fn control_arial_family(&self) -> &'static str {
        "Arial"
    }

    fn compatible_named_family(&self, _: &str) -> Option<&'static str> {
        None
    }

    fn localized_sans_serif(&self, _: &str) -> Option<&'static str> {
        None
    }

    fn html_layout_font_size(&self, size: f32) -> f32 {
        size
    }

    fn face_override(
        &self,
        _: &Database,
        _: &str,
        _: &[String],
        _: u16,
        _: bool,
    ) -> ControlFlow<Option<ID>> {
        ControlFlow::Continue(())
    }
}

pub(in crate::markdown::svg_rasterize) fn font_platform() -> impl PlatformFontStrategy {
    #[cfg(any(windows, target_os = "macos", target_os = "ios"))]
    let selected = NativeFonts;
    #[cfg(not(any(windows, target_os = "macos", target_os = "ios")))]
    let selected = FontconfigFonts;
    selected
}

pub(in crate::markdown::svg_rasterize) fn localized_font_family(
    family: &str,
    localized: &str,
) -> Option<String> {
    let is_generic = |name: &str| name.trim().eq_ignore_ascii_case("sans-serif");
    family.split(',').any(is_generic).then(|| {
        family
            .split(',')
            .map(str::trim)
            .filter(|name| {
                !matches!(
                    name.to_ascii_lowercase().as_str(),
                    "-apple-system" | "blinkmacsystemfont"
                )
            })
            .map(|name| if is_generic(name) { localized } else { name })
            .collect::<Vec<_>>()
            .join(", ")
    })
}

#[cfg(any(windows, target_os = "macos", target_os = "ios"))]
struct NativeFonts;

#[cfg(any(windows, target_os = "macos", target_os = "ios"))]
impl PlatformFontStrategy for NativeFonts {
    #[cfg(target_os = "macos")]
    fn paint_family(&self, face: &FaceInfo) -> Option<String> {
        paint_family::paint_family(face)
    }

    fn installed_paths(&self, families: &BTreeSet<&str>) -> BTreeSet<PathBuf> {
        let paths = self.with_temporary_font_objects(|| super::native_system_font_paths(families));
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
        let _inventory = super::native_paths::FontInventoryScope::enter();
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
        use super::super::sources::{bold_alias_id, is_internal_family};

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

#[cfg(test)]
mod tests {
    use super::{Database, Family, FontconfigFonts, PlatformFontStrategy, font_platform};
    use std::collections::BTreeSet;
    use std::ops::ControlFlow;

    struct DefaultPlatform;

    impl PlatformFontStrategy for DefaultPlatform {
        fn installed_paths(&self, _: &BTreeSet<&str>) -> BTreeSet<std::path::PathBuf> {
            BTreeSet::new()
        }
    }

    #[test]
    fn default_paint_family_uses_first_family_and_rejects_empty() -> Result<(), &'static str> {
        let mut database = Database::new();
        database
            .load_font_data(crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES.to_vec());
        let mut face = database
            .faces()
            .next()
            .ok_or("fixture face missing")?
            .clone();
        let expected = face.families.first().ok_or("family missing")?.0.clone();
        assert_eq!(DefaultPlatform.paint_family(&face), Some(expected));
        face.families.clear();
        assert_eq!(DefaultPlatform.paint_family(&face), None);
        Ok(())
    }

    #[test]
    fn fontconfig_keeps_generic_system_alias_and_ordinary_face_selection() {
        let strategy = FontconfigFonts;
        assert_eq!(strategy.system_alias(), Family::SansSerif);
        assert_eq!(
            strategy.face_override(&Database::new(), "Arial", &[], 400, false),
            ControlFlow::Continue(())
        );
    }

    #[test]
    fn fontconfig_uses_the_default_html_font_frame_scope() {
        let strategy = FontconfigFonts;
        let calls = std::cell::Cell::new(0);
        let result = strategy.with_html_font_frame(|| {
            calls.set(calls.get() + 1);
            "completed"
        });
        assert_eq!(result, "completed");
        assert_eq!(calls.get(), 1);
    }

    #[test]
    fn default_platform_keeps_optional_families_unconfigured() {
        let strategy = DefaultPlatform;
        assert!(
            strategy
                .installed_paths(&BTreeSet::from(["Arial"]))
                .is_empty()
        );
        assert_eq!(strategy.installed_system_ui_family(), None);
        assert_eq!(strategy.cjk_fallback_family(), None);
        assert_eq!(strategy.html_sans_serif_family(), "Arial");
        assert_eq!(strategy.control_arial_family(), "Arial");
        assert_eq!(strategy.html_layout_font_size(13.5), 13.5);
        assert_eq!(strategy.compatible_named_family("Arial"), None);
        assert_eq!(strategy.localized_sans_serif("ja-JP"), None);
    }

    #[test]
    fn selected_platform_owns_html_generic_sans_serif_family() {
        #[cfg(target_os = "macos")]
        let expected = "Helvetica";
        #[cfg(not(target_os = "macos"))]
        let expected = "Arial";
        assert_eq!(font_platform().html_sans_serif_family(), expected);
    }
}
