use super::{embedded_drawio_text_markup, is_drawio_text_svg};
use crate::markdown::svg_rasterize::SvgRasterizeOps;
use base64::{Engine, engine::general_purpose::STANDARD};

#[test]
fn selects_only_drawio_root_with_text() {
    assert!(is_drawio_text_svg(
        r#"<svg aria-roledescription="drawio"><text>日本語</text></svg>"#
    ));
    assert!(!is_drawio_text_svg(
        r#"<svg><g aria-roledescription="drawio"><text>日本語</text></g></svg>"#
    ));
    assert!(!is_drawio_text_svg(
        r#"<svg aria-roledescription="drawio"><rect/></svg>"#
    ));
    assert!(!is_drawio_text_svg(
        r#"<svg aria-roledescription="drawio"><text>"#
    ));
}

#[test]
fn drawio_root_text_rasterizes_visible_glyphs() -> Result<(), Box<dyn std::error::Error>> {
    let svg = r#"<svg xmlns="http://www.w3.org/2000/svg" aria-roledescription="drawio" width="160" height="40"><text x="1" y="30" font-family="sans-serif" font-size="24">Label</text></svg>"#;
    let raster = SvgRasterizeOps::rasterize_svg(svg, 1.0)?;
    assert!(
        raster
            .rgba
            .as_chunks::<4>()
            .0
            .iter()
            .any(|pixel| pixel[3] > 0)
    );
    Ok(())
}

#[test]
fn embedded_text_detection_checks_document_and_image_types() {
    let nested = STANDARD.encode("<svg><text>hello</text></svg>");
    let image = format!(r#"<image xlink:href="data:image/svg+xml;base64,{nested}"/>"#);
    let wrap = |role: &str, image: &str| {
        format!(
            r#"<svg xmlns:xlink="http://www.w3.org/1999/xlink" aria-roledescription="{role}">{image}</svg>"#
        )
    };
    assert!(embedded_drawio_text_markup(&wrap("drawio", &image)).is_some());
    let nested_role = format!(r#"<g aria-roledescription="drawio">{image}</g>"#);
    assert!(embedded_drawio_text_markup(&wrap("other", &nested_role)).is_none());
    let raster = r#"<image href="data:image/png;base64,YQ==" data-hint="data:image/svg+xml"/>"#;
    assert!(embedded_drawio_text_markup(&wrap("drawio", raster)).is_none());
    let missing_href = r#"<image data-hint="data:image/svg+xml"/>"#;
    assert!(embedded_drawio_text_markup(&wrap("drawio", missing_href)).is_none());
    for payload in ["%%%", "/w==", "PG5vdC14bWw+", "PHN2Zz48cmVjdC8+PC9zdmc+"] {
        let invalid = format!(r#"<image href="data:image/svg+xml;base64,{payload}"/>"#);
        assert!(embedded_drawio_text_markup(&wrap("drawio", &invalid)).is_none());
    }
    let invalid_url = r#"<image href="not-a-data-url"/>"#;
    assert!(embedded_drawio_text_markup(&wrap("drawio", invalid_url)).is_none());
    assert!(
        embedded_drawio_text_markup(
            "<svg aria-roledescription=\"drawio\"><image href=\"data:image/svg+xml"
        )
        .is_none()
    );
}

#[cfg(target_os = "macos")]
#[test]
fn portable_names_reject_unknown_internal_aliases() {
    let normal = r#"<svg><text font-family="sans-serif">x</text></svg>"#;
    assert_eq!(
        super::portable_font_names(normal.to_owned()).as_deref(),
        Ok(normal)
    );
    let missing = r#"<svg><text font-family="__krr_native_html_face_missing">x</text></svg>"#;
    assert!(super::portable_font_names(missing.to_owned()).is_err());
    assert!(super::portable_font_names("<svg>".to_owned()).is_err());
}

#[test]
fn embedded_drawio_text_preserves_bold_font() -> Result<(), Box<dyn std::error::Error>> {
    let bold = embedded_text_document("bold");
    let regular = embedded_text_document("normal");
    assert!(embedded_drawio_text_markup(&bold).is_some());
    let bold = SvgRasterizeOps::rasterize_svg(&bold, 1.0)?;
    let regular = SvgRasterizeOps::rasterize_svg(&regular, 1.0)?;
    let opacity = |image: &super::RasterizedSvg| {
        image
            .rgba
            .as_chunks::<4>()
            .0
            .iter()
            .map(|pixel| u64::from(pixel[3]))
            .sum::<u64>()
    };
    assert!(
        opacity(&bold) > opacity(&regular),
        "embedded bold face must paint more ink"
    );
    Ok(())
}

fn embedded_text_document(weight: &str) -> String {
    let svg = format!(
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="160" height="40"><text x="1" y="30" font-family="sans-serif" font-size="24" font-weight="{weight}">Bold text</text></svg>"#
    );
    let encoded = STANDARD.encode(svg);
    format!(
        r#"<svg xmlns="http://www.w3.org/2000/svg" aria-roledescription="drawio" width="160" height="40"><image width="160" height="40" href="data:image/svg+xml;base64,{encoded}"/></svg>"#
    )
}
