use super::{Records, face};

pub(super) fn capture(
    svg: &str,
    options: &resvg::usvg::Options<'static>,
    selected_records: Records,
    fallback_records: Records,
) -> Result<serde_json::Value, String> {
    let tree = crate::markdown::svg_rasterize::text_shaping::with_validated_tree_parse(|| {
        resvg::usvg::Tree::from_str(svg, options)
    })
    .map_err(|error| error.to_string())?;
    let text = match tree.node_by_id("weight-runs") {
        Some(resvg::usvg::Node::Text(text)) => text,
        _ => return Err("mixed-weight SVG text node missing".into()),
    };
    let spans = trace_spans(text, tree.fontdb())?;
    let selected = captured(&selected_records)?;
    let fallback = captured(&fallback_records)?;
    Ok(
        serde_json::json!({"spans": spans, "initialFontSelections": selected,
        "fallbackSelections": fallback}),
    )
}

fn trace_spans(
    text: &resvg::usvg::Text,
    database: &resvg::usvg::fontdb::Database,
) -> Result<Vec<serde_json::Value>, String> {
    text.chunks()
        .iter()
        .flat_map(|chunk| chunk.spans())
        .zip(text.layouted())
        .map(|(requested, span)| face::span_record(requested, span, database))
        .collect()
}

fn captured(records: &Records) -> Result<Vec<serde_json::Value>, String> {
    records
        .lock()
        .map(|records| records.clone())
        .map_err(|_| "font trace lock poisoned".into())
}

const TRACE_FIXTURE: &str = "<svg xmlns='http://www.w3.org/2000/svg' width='100' height='40'><text id='weight-runs' y='20' font-family='sans-serif'>ABC</text></svg>";

fn bundled_trace_options() -> Result<resvg::usvg::Options<'static>, String> {
    let mut database = resvg::usvg::fontdb::Database::new();
    database.load_font_data(crate::markdown::svg_rasterize::font_file_fixture::FONT_BYTES.to_vec());
    let family = database.faces().next().ok_or("font face missing")?.families[0]
        .0
        .clone();
    database.set_sans_serif_family(family);
    Ok(resvg::usvg::Options {
        fontdb: std::sync::Arc::new(database),
        ..Default::default()
    })
}

#[test]
fn captures_shaped_span_using_bundled_font() -> Result<(), String> {
    let options = bundled_trace_options()?;
    let records = || std::sync::Arc::new(std::sync::Mutex::new(Vec::new()));
    let report = capture(TRACE_FIXTURE, &options, records(), records())?;
    assert!(
        report["spans"]
            .as_array()
            .is_some_and(|spans| !spans.is_empty())
    );
    Ok(())
}

#[test]
fn weight_trace_rejects_a_font_database_without_the_shaped_face() -> Result<(), String> {
    let options = bundled_trace_options()?;
    let tree = crate::markdown::svg_rasterize::text_shaping::with_validated_tree_parse(|| {
        resvg::usvg::Tree::from_str(TRACE_FIXTURE, &options)
    })
    .map_err(|error| error.to_string())?;
    let Some(resvg::usvg::Node::Text(text)) = tree.node_by_id("weight-runs") else {
        return Err("text fixture missing".into());
    };
    assert!(
        text.layouted()
            .iter()
            .any(|span| !span.positioned_glyphs.is_empty())
    );
    assert_eq!(
        trace_spans(text, &resvg::usvg::fontdb::Database::new())
            .err()
            .as_deref(),
        Some("layout font face missing")
    );
    Ok(())
}
