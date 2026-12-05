use super::super::super::PreparedSpan;
use super::{ACTIVE, MAX_EVENTS, MAX_GLYPHS_PER_EVENT};
use resvg::usvg;
use std::collections::HashSet;

pub(in crate::markdown::svg_rasterize) fn exclude_selected_routes(
    ids: &mut HashSet<String>,
    document: &usvg::roxmltree::Document<'_>,
) -> bool {
    ACTIVE.with(|active| {
        let mut active = active.borrow_mut();
        let Some(snapshot) = active.as_mut() else {
            return false;
        };
        let selected = selected_route_ids(snapshot, document);
        if selected.is_empty() {
            return false;
        }
        let removed = selected.iter().filter(|id| ids.remove(*id)).count();
        snapshot.routes.push(serde_json::json!({
            "outcome": "tree-force-skia",
            "matchingTextCount": selected.len(),
            "removedResvgTextCount": removed,
        }));
        removed > 0
    })
}

fn selected_route_ids(
    snapshot: &super::Snapshot,
    document: &usvg::roxmltree::Document<'_>,
) -> Vec<String> {
    let Some(id) = snapshot.target_text_id.as_deref() else {
        return Vec::new();
    };
    let Some(family) = snapshot.target_font_family.as_deref() else {
        return vec![id.to_owned()];
    };
    document
        .descendants()
        .filter(|node| node.has_tag_name("text"))
        .filter(|node| {
            node.attribute("font-family").is_some_and(|value| {
                value.split(',').any(|name| {
                    name.trim()
                        .trim_matches(['\'', '"'])
                        .eq_ignore_ascii_case(family)
                })
            })
        })
        .filter_map(|node| node.attribute("id").map(str::to_owned))
        .collect()
}

pub(in crate::markdown::svg_rasterize) fn record_tree_route(
    all_text_verified: bool,
    ids: &HashSet<String>,
) {
    ACTIVE.with(|active| {
        let mut active = active.borrow_mut();
        let Some(snapshot) = active.as_mut() else {
            return;
        };
        let Some(id) = snapshot.target_text_id.as_deref() else {
            return;
        };
        snapshot.routes.push(serde_json::json!({
            "outcome": "tree-routing",
            "allTextVerified": all_text_verified,
            "targetInResvgIds": ids.contains(id),
        }));
    });
}

pub(in crate::markdown::svg_rasterize) fn record_source(
    span: &PreparedSpan,
    raster_scale: f32,
    glyph_index: Option<usize>,
) {
    ACTIVE.with(|active| {
        let mut active = active.borrow_mut();
        let Some(snapshot) = active.as_mut() else {
            return;
        };
        snapshot.pending_source = None;
        if snapshot
            .target_text
            .as_deref()
            .is_some_and(|text| glyph_text(span) != text)
        {
            return;
        }
        snapshot.pending_source_oversized =
            span.glyphs.len() > MAX_GLYPHS_PER_EVENT || span.glyphs.len() != span.glyph_ids.len();
        if snapshot.pending_source_oversized || snapshot.events.len() >= MAX_EVENTS {
            return;
        }
        snapshot.pending_source = Some(source_value(span, raster_scale, glyph_index));
    });
}

fn glyph_text(span: &PreparedSpan) -> String {
    span.glyphs
        .iter()
        .map(|glyph| glyph.text.as_str())
        .collect()
}

fn source_value(
    span: &PreparedSpan,
    raster_scale: f32,
    glyph_index: Option<usize>,
) -> serde_json::Value {
    let chunk = span.chunk_alignment.map(|alignment| {
        serde_json::json!({
            "cssScale": alignment.css_scale,
            "paintCssSize": alignment.paint_css_size,
        })
    });
    serde_json::json!({
            "spanFontSize": span.font_size,
            "rasterScale": raster_scale,
            "drawGlyphIndex": glyph_index,
            "xAlignment": alignment_value(span),
            "chunkAlignment": chunk,
            "fallbackAlignment": span.fallback_alignment.as_ref().map(|alignment| serde_json::json!({
                "cssScale": alignment.css_scale,
                "paintCssSize": alignment.paint_css_size,
                "positionCount": alignment.css_positions.len(),
            })),
            "glyphs": glyph_values(span),
    })
}

fn alignment_value(span: &PreparedSpan) -> Option<serde_json::Value> {
    span.x_alignment.map(|alignment| {
        serde_json::json!({
            "anchorX": alignment.anchor_x,
            "originSnapCssScale": alignment.origin_snap_css_scale,
            "layout": alignment.layout.map(|layout| serde_json::json!({
                "width": layout.width,
                "anchor": format!("{:?}", layout.anchor),
                "cssScale": layout.css_scale,
            })),
        })
    })
}

fn glyph_values(span: &PreparedSpan) -> Vec<serde_json::Value> {
    let first = span.glyphs.first().map(|glyph| glyph.transform());
    span.glyphs.iter().zip(&span.glyph_ids).map(|(glyph, id)| {
        let transform = glyph.transform();
        serde_json::json!({
            "id": id,
            "fontSize": glyph.font_size(),
            "relativePosition": first.map(|origin| [transform.tx - origin.tx, transform.ty - origin.ty]),
            "transform": [transform.sx, transform.ky, transform.kx, transform.sy, transform.tx, transform.ty],
        })
    }).collect()
}
