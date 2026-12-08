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

#[cfg(test)]
#[path = "svg_rasterize_text_usvg_cmap_probe_weight_trace_spans_tests.rs"]
mod tests;
