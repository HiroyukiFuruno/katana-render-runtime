#[cfg(all(test, target_os = "macos"))]
pub(super) use html::raster_observer as observation;
use resvg::usvg;
use std::sync::{Arc, OnceLock};
#[path = "svg_rasterize_html_font.rs"]
mod html;

#[cfg(all(test, target_os = "macos"))]
pub(in crate::markdown::svg_rasterize) use html::DiscoveryMode;
pub(in crate::markdown::svg_rasterize) use html::{
    DatabaseKey, MeasuredDatabase, html_font_db_for_measured_text, measured_database,
};
#[cfg(target_os = "macos")]
pub(super) use html::{
    bold_alias_id, has_native_interface_candidate, is_interface_face, is_internal_family,
    is_system_ui_primary,
};

pub(super) use html::HtmlFontRequest;
#[cfg(test)]
pub(super) use html::html_font_db_for_text;
pub(super) use html::html_rasterizer_options;
#[cfg(target_os = "macos")]
pub(super) use html::is_cjk_character;
#[cfg(target_os = "macos")]
pub(super) use html::needs_native_script_fallback;
pub(super) use html::platform;
#[cfg(all(test, target_os = "macos"))]
pub(super) use html::record_actual_selected_face;
#[cfg(test)]
pub(super) use html::{
    HtmlFontMemorySnapshot, current_process_rss_kib, html_font_db_for_markup,
    html_font_memory_snapshot,
};

static BUNDLED_SANS_SERIF_FONT: &[u8] = include_bytes!("../../assets/fonts/NotoSans-Regular.ttf");
static ARCHITECTS_DAUGHTER_FONT: &[u8] =
    include_bytes!("../../assets/fonts/ArchitectsDaughter-Regular.ttf");
static ROCK_SALT_FONT: &[u8] = include_bytes!("../../assets/fonts/RockSalt-Regular.ttf");
static PERMANENT_MARKER_FONT: &[u8] =
    include_bytes!("../../assets/fonts/PermanentMarker-Regular.ttf");
const SANS_SERIF_FAMILIES: &[&str] = &[
    "Noto Sans",
    "Noto Sans JP",
    "Noto Sans CJK JP",
    "Hiragino Sans",
    "Yu Gothic",
    "Meiryo",
    "Arial",
    "DejaVu Sans",
    "Liberation Sans",
];
const SERIF_FAMILIES: &[&str] = &[
    "Noto Serif JP",
    "Noto Serif CJK JP",
    "Hiragino Mincho ProN",
    "Yu Mincho",
    "Noto Serif",
    "Times New Roman",
    "DejaVu Serif",
    "Liberation Serif",
    "Noto Sans",
];
const MONOSPACE_FAMILIES: &[&str] = &[
    "Noto Sans Mono CJK JP",
    "Noto Sans Mono",
    "SFMono-Regular",
    "Menlo",
    "Consolas",
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Noto Sans",
];
const CURSIVE_FAMILIES: &[&str] = &[
    "Comic Sans MS",
    "Apple Chancery",
    "Z003",
    "URW Chancery L",
    "Noto Sans",
];
const FANTASY_FAMILIES: &[&str] = &["Impact", "Papyrus", "D050000L", "Noto Sans"];

pub(super) fn rasterizer_options() -> usvg::Options<'static> {
    rasterizer_options_with_font_db(bundled_font_db())
}

pub(super) fn rasterizer_options_with_font_db(
    fontdb: std::sync::Arc<usvg::fontdb::Database>,
) -> usvg::Options<'static> {
    usvg::Options {
        fontdb,
        image_href_resolver: super::embedded_background::image_resolver(),
        ..usvg::Options::default()
    }
}

pub(super) fn bundled_font_db() -> std::sync::Arc<usvg::fontdb::Database> {
    static FONT_DB: std::sync::OnceLock<std::sync::Arc<usvg::fontdb::Database>> =
        std::sync::OnceLock::new();
    std::sync::Arc::clone(FONT_DB.get_or_init(|| {
        let mut db = usvg::fontdb::Database::new();
        /* WHY: 公開 SVG rasterizer の pixel 出力を host font から独立させる。 */
        db.load_font_source(bundled_font_source());
        configure_generic_families(&mut db);
        std::sync::Arc::new(db)
    }))
}

fn bundled_font_source() -> usvg::fontdb::Source {
    static DATA: OnceLock<Arc<dyn AsRef<[u8]> + Send + Sync>> = OnceLock::new();
    /* WHY: HTMLとSVGの書体DBが実行ファイルの同じ読み取り専用データを参照する。 */
    usvg::fontdb::Source::Binary(Arc::clone(
        DATA.get_or_init(|| Arc::new(BUNDLED_SANS_SERIF_FONT)),
    ))
}

pub(super) fn requested_drawio_font_source(family: &str) -> Option<usvg::fontdb::Source> {
    let (data, slot) = match family {
        "architects daughter" => (ARCHITECTS_DAUGHTER_FONT, &ARCHITECTS_DAUGHTER_SOURCE),
        "rock salt" => (ROCK_SALT_FONT, &ROCK_SALT_SOURCE),
        "permanent marker" => (PERMANENT_MARKER_FONT, &PERMANENT_MARKER_SOURCE),
        _ => return None,
    };
    /* WHY: 公式フォントは固定バイト列を共有し、HTML計測とSVG rasterizeの両方を同じsourceに束縛する。 */
    Some(usvg::fontdb::Source::Binary(Arc::clone(
        slot.get_or_init(|| Arc::new(data)),
    )))
}

impl super::SvgRasterizeOps {
    pub(crate) fn has_bundled_drawio_font(family: &str) -> bool {
        requested_drawio_font_source(&family.to_ascii_lowercase()).is_some()
    }
}

static ARCHITECTS_DAUGHTER_SOURCE: OnceLock<Arc<dyn AsRef<[u8]> + Send + Sync>> = OnceLock::new();
static ROCK_SALT_SOURCE: OnceLock<Arc<dyn AsRef<[u8]> + Send + Sync>> = OnceLock::new();
static PERMANENT_MARKER_SOURCE: OnceLock<Arc<dyn AsRef<[u8]> + Send + Sync>> = OnceLock::new();

pub(super) fn configure_generic_families(database: &mut usvg::fontdb::Database) {
    database.set_sans_serif_family(first_available_family(database, SANS_SERIF_FAMILIES));
    database.set_serif_family(first_available_family(database, SERIF_FAMILIES));
    database.set_monospace_family(first_available_family(database, MONOSPACE_FAMILIES));
    database.set_cursive_family(first_available_family(database, CURSIVE_FAMILIES));
    database.set_fantasy_family(first_available_family(database, FANTASY_FAMILIES));
}

#[cfg(any(target_os = "macos", windows))]
pub(super) fn copy_generic_families(
    original: &usvg::fontdb::Database,
    database: &mut usvg::fontdb::Database,
) {
    use usvg::fontdb::Family;

    database.set_serif_family(original.family_name(&Family::Serif).to_owned());
    database.set_sans_serif_family(original.family_name(&Family::SansSerif).to_owned());
    database.set_cursive_family(original.family_name(&Family::Cursive).to_owned());
    database.set_fantasy_family(original.family_name(&Family::Fantasy).to_owned());
    database.set_monospace_family(original.family_name(&Family::Monospace).to_owned());
}

fn first_available_family(
    database: &usvg::fontdb::Database,
    candidates: &'static [&'static str],
) -> &'static str {
    candidates
        .iter()
        .copied()
        .find(|family| font_family_is_available(database, family))
        .unwrap_or("Noto Sans")
}

fn font_family_is_available(database: &usvg::fontdb::Database, family: &str) -> bool {
    database
        .faces()
        .any(|face| face.families.iter().any(|name| name.0 == family))
}

#[cfg(target_os = "macos")]
pub(super) use html::rasterize_html_known_or_eager;

#[cfg(test)]
mod tests {
    use super::{
        Arc, BUNDLED_SANS_SERIF_FONT, CURSIVE_FAMILIES, FANTASY_FAMILIES, bundled_font_db,
        bundled_font_source, configure_generic_families, first_available_family,
    };
    use resvg::usvg;

    #[test]
    fn bundled_font_databases_use_the_embedded_bytes_without_copying() {
        let database = bundled_font_db();
        let source = database
            .faces()
            .next()
            .and_then(|face| database.face_source(face.id));
        assert!(matches!(
            (source, bundled_font_source()),
            (Some((usvg::fontdb::Source::Binary(svg), _)), usvg::fontdb::Source::Binary(html))
                if Arc::ptr_eq(&svg, &html)
                    && std::ptr::eq(svg.as_ref().as_ref(), BUNDLED_SANS_SERIF_FONT)
        ));
    }

    #[test]
    fn bundled_font_resolves_every_generic_family_without_host_fonts() {
        let mut database = usvg::fontdb::Database::new();
        database.load_font_data(BUNDLED_SANS_SERIF_FONT.to_vec());
        configure_generic_families(&mut database);

        for family in [
            usvg::fontdb::Family::SansSerif,
            usvg::fontdb::Family::Serif,
            usvg::fontdb::Family::Monospace,
            usvg::fontdb::Family::Cursive,
            usvg::fontdb::Family::Fantasy,
        ] {
            assert!(
                database
                    .query(&usvg::fontdb::Query {
                        families: &[family],
                        weight: usvg::fontdb::Weight::BOLD,
                        stretch: usvg::fontdb::Stretch::Normal,
                        style: usvg::fontdb::Style::Italic,
                    })
                    .is_some()
            );
        }
    }

    #[test]
    fn generic_sans_serif_prefers_the_bundled_font() {
        let mut database = usvg::fontdb::Database::new();
        database.load_font_data(BUNDLED_SANS_SERIF_FONT.to_vec());
        configure_generic_families(&mut database);
        let face = database
            .query(&usvg::fontdb::Query {
                families: &[usvg::fontdb::Family::SansSerif],
                weight: usvg::fontdb::Weight::NORMAL,
                stretch: usvg::fontdb::Stretch::Normal,
                style: usvg::fontdb::Style::Normal,
            })
            .and_then(|id| database.face(id));

        assert!(face.is_some_and(|face| {
            face.families.iter().any(|family| family.0 == "Noto Sans")
                && matches!(face.source, usvg::fontdb::Source::Binary(_))
        }));
    }

    #[test]
    fn unavailable_family_list_uses_the_bundled_fallback_name() {
        let database = usvg::fontdb::Database::new();

        assert_eq!(first_available_family(&database, &["Missing"]), "Noto Sans");
    }

    #[test]
    fn fantasy_generic_candidates_include_the_linux_urw_source_family() {
        assert!(FANTASY_FAMILIES.contains(&"D050000L"));
    }

    #[test]
    fn cursive_generic_candidates_include_the_linux_z003_source_family() {
        assert!(CURSIVE_FAMILIES.contains(&"Z003"));
    }
}
