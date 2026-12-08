use super::{FaceMetadata, usvg};
use skrifa::{FontRef, MetadataProvider, raw::TableProvider};

pub(super) fn parsed_face_metadata(
    bytes: &[u8],
    index: u32,
    variations: Option<&[usvg::FontVariation]>,
) -> Option<FaceMetadata> {
    let font = FontRef::from_index(bytes, index).ok()?;
    let metrics = font_metrics_at(&font, variations);
    let variable = !font.axes().is_empty();
    let color_or_bitmap = unsupported_paint_source(&font);
    Some(FaceMetadata {
        upem: font.head().ok()?.units_per_em() as f32,
        unsupported: (variable && variations.is_none()) || color_or_bitmap,
        ascent: metrics.ascent.round(),
        descent: metrics.descent.round(),
        x_height: metrics.x_height,
    })
}

fn unsupported_paint_source(font: &FontRef<'_>) -> bool {
    let has_outline = font.glyf().is_ok() || font.cff().is_ok() || font.cff2().is_ok();
    font.colr().is_ok()
        || font.svg().is_ok()
        || font.cbdt().is_ok()
        || font.sbix().is_ok()
        || (!font.bitmap_strikes().is_empty() && !has_outline)
}

fn font_metrics_at(
    font: &FontRef<'_>,
    variations: Option<&[usvg::FontVariation]>,
) -> skrifa::metrics::Metrics {
    let location = match variations {
        Some(axes) => font.axes().location(
            axes.iter()
                .map(|axis| (skrifa::Tag::from_be_bytes(axis.tag), axis.value)),
        ),
        None => font.axes().location(std::iter::empty::<(&str, f32)>()),
    };
    font.metrics(skrifa::prelude::Size::unscaled(), &location)
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::{FontRef, MetadataProvider, parsed_face_metadata};

    #[test]
    fn monochrome_bitmap_strikes_do_not_reject_courier_outline_face()
    -> Result<(), Box<dyn std::error::Error>> {
        let bytes = std::fs::read("/System/Library/Fonts/Supplemental/Courier New.ttf")?;
        let font = FontRef::from_index(&bytes, 0)?;
        assert!(!font.bitmap_strikes().is_empty());
        let metadata = parsed_face_metadata(&bytes, 0, None).ok_or("font metadata unavailable")?;
        assert!(!metadata.unsupported);
        Ok(())
    }
}
