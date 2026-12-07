use super::{FAMILY, SourceProof, TypefaceMetrics, Weight};

#[cfg(test)]
#[path = "svg_rasterize_html_glyph_typeface_report_tests.rs"]
mod tests;

fn source_proof_fields(source: Option<SourceProof>) -> (Option<bool>, Option<bool>) {
    source.map_or((None, None), |proof| {
        (Some(proof.bytes_equal), Some(proof.index_equal))
    })
}

pub(super) fn report_typeface(
    face: &resvg::usvg::fontdb::FaceInfo,
    file: &skia_safe::Typeface,
    system: &skia_safe::Typeface,
    file_source: SourceProof,
    system_source: Option<SourceProof>,
    metrics: &TypefaceMetrics,
    weight: Weight,
) {
    let (system_bytes_equal, system_index_equal) = source_proof_fields(system_source);
    eprintln!(
        "typeface family={FAMILY} weight={} postscript={} system_postscript={} resource_equal={} file_bytes_equal={} file_index_equal={} system_source={} system_bytes_equal={:?} system_index_equal={:?} glyphs={}/{} width_delta={:.4} pixel_delta_count={} pixel_delta_max={}",
        weight.0,
        face.post_script_name,
        system.post_script_name().unwrap_or_default(),
        file.resource_name() == system.resource_name(),
        file_source.bytes_equal,
        file_source.index_equal,
        system_source.is_some(),
        system_bytes_equal,
        system_index_equal,
        metrics.file_glyph_count,
        metrics.system_glyph_count,
        metrics.width_delta,
        metrics.pixel_delta.0,
        metrics.pixel_delta.1,
    );
}
