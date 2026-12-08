use super::{HtmlFontRequest, build_html_font_db};
use crate::markdown::svg_rasterize::font::requested_drawio_font_source;
use resvg::usvg::fontdb::{Family, Query};

const OFFICIAL_FAMILIES: [(&str, &str); 3] = [
    ("architects daughter", "Architects Daughter"),
    ("rock salt", "Rock Salt"),
    ("permanent marker", "Permanent Marker"),
];

#[test]
fn drawio_official_source_fonts_are_loaded_only_when_requested() {
    for (family, display_name) in OFFICIAL_FAMILIES {
        assert_requested_family(family, display_name);
    }
    let database = build_html_font_db(&request("helvetica"));
    assert!(!database.faces().any(|face| {
        face.families
            .iter()
            .any(|(name, _)| name.eq_ignore_ascii_case("Architects Daughter"))
    }));
}

fn assert_requested_family(family: &str, display_name: &str) {
    let database = build_html_font_db(&request(family));
    assert!(requested_drawio_font_source(family).is_some());
    assert!(
        database
            .query(&Query {
                families: &[Family::Name(display_name)],
                ..Query::default()
            })
            .is_some(),
        "requested Draw.io family was not loaded: {family}"
    );
}

fn request(family: &str) -> HtmlFontRequest {
    HtmlFontRequest {
        families: vec![family.to_string()],
        needs_cjk: false,
        needs_emoji: false,
        needs_unicode_fallback: false,
    }
}

#[cfg(target_os = "macos")]
#[test]
fn drawio_official_source_fonts_register_in_eager_and_known_databases() -> Result<(), String> {
    for (family, display_name) in OFFICIAL_FAMILIES {
        let request = HtmlFontRequest::from_text(family, "Draw.io");
        let eager = super::build_html_font_db(&request);
        let (known, proof) = super::build_known_html_font_db(&request);
        assert!(proof.current(&known));
        assert_registered(&eager, display_name);
        assert_registered(&known, display_name);
    }
    Ok(())
}

#[cfg(target_os = "macos")]
fn assert_registered(database: &resvg::usvg::fontdb::Database, family: &str) {
    assert!(
        database
            .query(&Query {
                families: &[Family::Name(family)],
                ..Query::default()
            })
            .is_some(),
        "missing registered Draw.io family: {family}"
    );
}
