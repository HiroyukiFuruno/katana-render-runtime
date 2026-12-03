use super::{ACTIVE, MAX_GLYPHS_PER_EVENT, Snapshot};
use resvg::usvg;

pub(super) fn selected_projection(snapshot: &Snapshot) -> serde_json::Value {
    serde_json::Value::Array(
        snapshot
            .events
            .iter()
            .map(|event| {
                serde_json::json!({
                    "typefaceFamily": event["typefaceFamily"],
                    "typefaceStyle": event["typefaceStyle"],
                    "glyphIds": event["glyphIds"],
                    "positions": event["positions"],
                    "origin": event["origin"],
                    "font": event["font"],
                    "sourceSpan": event["sourceSpan"],
                })
            })
            .collect(),
    )
}

pub(super) fn selected_route_projection(snapshot: &Snapshot) -> serde_json::Value {
    serde_json::Value::Array(snapshot.routes.clone())
}

pub(in crate::markdown::svg_rasterize) fn record_route(
    text: &usvg::Text,
    outcome: &str,
    database: Option<&usvg::fontdb::Database>,
) {
    ACTIVE.with(|active| {
        let mut active = active.borrow_mut();
        let Some(snapshot) = active.as_mut() else {
            return;
        };
        if !selected_text_route(snapshot, text) {
            return;
        }
        snapshot.routes.push(serde_json::json!({
            "textId": text.id(),
            "outcome": outcome,
            "faces": database.map(|database| face_projection(text, database)),
        }));
    });
}

fn selected_text_route(snapshot: &super::Snapshot, text: &usvg::Text) -> bool {
    snapshot.target_text_id.as_deref().map_or_else(
        || {
            snapshot
                .target_text
                .as_deref()
                .is_none_or(|target| text_glyph_text(text) == target)
        },
        |id| text.id() == id,
    )
}

fn text_glyph_text(text: &usvg::Text) -> String {
    text.layouted()
        .iter()
        .flat_map(|span| &span.positioned_glyphs)
        .map(|glyph| glyph.text.as_str())
        .collect()
}

fn face_projection(text: &usvg::Text, database: &usvg::fontdb::Database) -> Vec<serde_json::Value> {
    let mut seen = std::collections::HashSet::new();
    text.layouted()
        .iter()
        .flat_map(|span| &span.positioned_glyphs)
        .take(MAX_GLYPHS_PER_EVENT)
        .filter(|glyph| seen.insert(glyph.font))
        .filter_map(|glyph| database.face(glyph.font))
        .map(|face| serde_json::json!({ "postScriptName": face.post_script_name, "index": face.index }))
        .collect()
}
