use super::{GeneratedHtmlTextProvenance, HtmlTextRouting, tree_ids};
use resvg::usvg::{Options, Tree};
use std::{collections::HashSet, sync::Arc};

#[cfg(target_os = "macos")]
#[test]
fn cjk_raster_routing_preserves_other_verified_text() {
    let svg = wrap(
        r#"<text id="latin">Label</text><text id="cjk">予約</text><text id="mixed">A予約</text><text id="nested"><tspan>予約</tspan></text><text id="authored">予約</text>"#,
    );
    let document = resvg::usvg::roxmltree::Document::parse(&svg);
    let mut routing = HtmlTextRouting {
        ids: ["latin", "cjk", "mixed", "nested"]
            .map(str::to_owned)
            .into(),
        all_text_verified: true,
    };
    routing.prefer_skia_for_cjk(&document);
    assert!(!routing.all_text_verified);
    assert_eq!(routing.ids, HashSet::from(["latin".to_owned()]));
}

fn parse(svg: &str) -> Result<Tree, String> {
    let font_bytes = crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES.to_vec();
    let mut fontdb = resvg::usvg::fontdb::Database::new();
    fontdb.load_font_data(font_bytes);
    fontdb.set_sans_serif_family("Noto Sans");
    let options = Options {
        font_family: "Noto Sans".to_string(),
        fontdb: Arc::new(fontdb),
        ..Options::default()
    };
    Tree::from_str(svg, &options).map_err(|error| error.to_string())
}

fn recorded_markup(provenance: &mut GeneratedHtmlTextProvenance) -> String {
    provenance.record(
        r#"<text x="1" y="12" font-family="Noto Sans" fill="black">Label</text>"#.to_string(),
    )
}

fn wrap(markup: &str) -> String {
    format!(r#"<svg xmlns="http://www.w3.org/2000/svg" width="80" height="24">{markup}</svg>"#)
}

#[cfg(target_os = "macos")]
#[test]
fn selected_font_diagnostic_forces_verified_text_to_skia() -> Result<(), String> {
    use crate::markdown::svg_rasterize::{
        GeneratedClipProvenance, GlyphPaintDiagnostic, SvgRasterizeOps,
    };

    let mut provenance = GeneratedHtmlTextProvenance::default();
    let svg = wrap(&recorded_markup(&mut provenance));
    let tree = parse(&svg)?;
    let document = resvg::usvg::roxmltree::Document::parse(&svg);
    let id = document
        .as_ref()
        .map_err(|error| error.to_string())?
        .descendants()
        .find(|node| node.has_tag_name("text"))
        .and_then(|node| node.attribute("id"))
        .ok_or("generated text id missing")?;
    assert!(routing(&provenance, &svg)?.ids.contains(id));
    let diagnostic = GlyphPaintDiagnostic::for_svg_font("Label", id, "Noto Sans");
    SvgRasterizeOps::render_html_tree_with_text_provenance(
        &tree,
        1.0,
        &svg,
        &GeneratedClipProvenance::default(),
        &provenance,
        &document,
    )
    .map_err(|error| error.to_string())?;
    assert_forced_skia_routes(&diagnostic.route_projection());
    Ok(())
}

#[cfg(target_os = "macos")]
fn assert_forced_skia_routes(routes: &serde_json::Value) {
    assert_eq!(routes[0]["outcome"], "tree-force-skia");
    assert_eq!(routes[0]["removedResvgTextCount"], 1);
    assert_eq!(routes[1]["allTextVerified"], false);
    assert_eq!(routes[1]["targetInResvgIds"], false);
}

fn validated(
    provenance: &GeneratedHtmlTextProvenance,
    svg: &str,
) -> Result<HashSet<String>, String> {
    routing(provenance, svg).map(|routing| routing.ids)
}

fn routing(provenance: &GeneratedHtmlTextProvenance, svg: &str) -> Result<HtmlTextRouting, String> {
    let tree = parse(svg)?;
    let document = resvg::usvg::roxmltree::Document::parse(svg);
    let shared = provenance
        .validated_routing_with_document(&document, &tree)
        .map_err(|error| error.to_string())?;
    let original = provenance
        .validated_routing(svg, &tree)
        .map_err(|error| error.to_string())?;
    assert_eq!(shared.ids, original.ids);
    assert_eq!(shared.all_text_verified, original.all_text_verified);
    Ok(shared)
}

fn embedded_text_image(id: Option<&str>) -> String {
    let id_attribute = id.map_or_else(String::new, |value| format!("id='{value}'%20"));
    format!(
        r#"<image id="embedded" width="1" height="1" href="data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20width='1'%20height='1'%3E%3Ctext%20{id_attribute}font-family='Noto%20Sans'%20x='0'%20y='1'%3EX%3C/text%3E%3C/svg%3E"/>"#
    )
}

#[test]
fn exact_generated_text_markup_is_registered() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let svg = wrap(&markup);
    assert!(markup.starts_with("<text x=\"1\""));
    assert_eq!(
        validated(&provenance, &svg)?,
        HashSet::from(["krr-html-text-1".to_string()])
    );
    assert!(routing(&provenance, &svg)?.all_text_verified);
    Ok(())
}

#[test]
fn changed_markup_or_moved_id_is_not_registered() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let changed = wrap(&markup.replace("fill=\"black\"", "fill=\"red\""));
    let id = "krr-html-text-1";
    let text = markup.replace(&format!(" id=\"{id}\""), "");
    let moved = wrap(&format!("<g id=\"{id}\">{text}</g>"));
    for svg in [changed, moved] {
        assert!(validated(&provenance, &svg)?.is_empty());
        assert!(!routing(&provenance, &svg)?.all_text_verified);
    }
    Ok(())
}

#[test]
fn duplicate_source_id_disables_generated_text_routing() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let svg = wrap(&format!(r#"{markup}<path id="krr-html-text-1" d="M0 0"/>"#));
    assert!(validated(&provenance, &svg)?.is_empty());
    assert!(!routing(&provenance, &svg)?.all_text_verified);
    Ok(())
}

#[test]
fn embedded_svg_text_duplicate_rejects_only_colliding_registration() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let nested = r#"<image id="embedded" width="1" height="1" href="data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20width='1'%20height='1'%3E%3Ctext%20id='krr-html-text-1'%20font-family='Noto%20Sans'%20x='0'%20y='1'%3EX%3C/text%3E%3C/svg%3E"/>"#;
    let svg = wrap(&format!("{nested}{markup}"));
    let tree = parse(&svg)?;
    let ids = tree_ids(&tree);
    assert_eq!(ids.counts["krr-html-text-1"].len(), 2);
    assert!(
        provenance
            .validated_ids(&svg, &tree)
            .map_err(|error| error.to_string())?
            .is_empty()
    );
    Ok(())
}

#[test]
fn embedded_svg_text_without_id_disables_complete_routing() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let svg = wrap(&format!("{}{markup}", embedded_text_image(None)));
    let routing = routing(&provenance, &svg)?;
    assert_eq!(routing.ids, HashSet::from(["krr-html-text-1".to_string()]));
    assert!(!routing.all_text_verified);
    Ok(())
}

#[test]
fn embedded_svg_text_with_foreign_id_disables_complete_routing() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let svg = wrap(&format!("{}{markup}", embedded_text_image(Some("foreign"))));
    let routing = routing(&provenance, &svg)?;
    assert_eq!(routing.ids, HashSet::from(["krr-html-text-1".to_string()]));
    assert!(!routing.all_text_verified);
    Ok(())
}

#[test]
fn empty_provenance_never_claims_complete_text_routing() -> Result<(), String> {
    let provenance = GeneratedHtmlTextProvenance::default();
    let svg = wrap(r#"<text font-family="Noto Sans" x="1" y="12">Label</text>"#);
    let routing = routing(&provenance, &svg)?;
    assert!(routing.ids.is_empty());
    assert!(!routing.all_text_verified);
    Ok(())
}

#[test]
fn unrelated_duplicate_ids_do_not_disable_generated_text_routing() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let duplicate_paths = r#"<path id="shared" d="M1 1H5V5Z"/><path id="shared" d="M2 2H6V6Z"/>"#;
    let svg = wrap(&format!("{markup}{duplicate_paths}"));
    assert_eq!(
        validated(&provenance, &svg)?,
        HashSet::from(["krr-html-text-1".to_string()])
    );
    Ok(())
}

#[test]
fn partial_generated_text_registration_disables_complete_routing() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let first = recorded_markup(&mut provenance);
    let second = recorded_markup(&mut provenance);
    let changed = second.replace("Label", "Changed");
    let svg = wrap(&format!("{first}{changed}"));
    let routing = routing(&provenance, &svg)?;
    assert_eq!(routing.ids, HashSet::from(["krr-html-text-1".to_string()]));
    assert!(!routing.all_text_verified);
    Ok(())
}

#[test]
fn malformed_source_is_rejected_when_provenance_exists() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let _ = recorded_markup(&mut provenance);
    let tree = parse(r#"<svg xmlns="http://www.w3.org/2000/svg" width="80" height="24"/>"#)?;
    assert!(provenance.validated_ids("<svg>", &tree).is_err());
    Ok(())
}

#[test]
fn shared_document_hash_ranges_follow_original_utf8_source() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    let markup = recorded_markup(&mut provenance);
    let svg = wrap(&format!("<!-- 日本語の前置き -->{markup}"));
    assert!(routing(&provenance, &svg)?.all_text_verified);
    Ok(())
}

#[test]
fn unmarkable_markup_preserves_input_and_next_generated_id() -> Result<(), String> {
    let mut provenance = GeneratedHtmlTextProvenance::default();
    for markup in [
        r#"<path d="M0 0"/>"#,
        r#"<text x="1""#,
        r#"<text id="authored">A</text>"#,
    ] {
        assert_eq!(provenance.record(markup.to_owned()), markup);
        assert!(provenance.entries.is_empty());
    }
    let marked = recorded_markup(&mut provenance);
    assert_eq!(provenance.entries.len(), 1);
    assert_eq!(
        validated(&provenance, &wrap(&marked))?,
        HashSet::from(["krr-html-text-1".to_owned()])
    );
    let second = recorded_markup(&mut provenance);
    assert_eq!(provenance.entries.len(), 2);
    assert_eq!(
        validated(&provenance, &wrap(&format!("{marked}{second}")))?,
        HashSet::from(["krr-html-text-1".to_owned(), "krr-html-text-2".to_owned()])
    );
    Ok(())
}
