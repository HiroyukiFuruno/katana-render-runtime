use super::{
    DiagramBlock, DiagramColorPreset, DiagramKind, DiagramResult, DrawioRendererOps, RasterizedSvg,
    SIMPLE_DRAWIO_XML, TestResult, drawio_block, missing_runtime_path, test_error,
};

pub(super) fn assert_missing_drawio_runtime(kind: DiagramKind) -> TestResult<()> {
    let missing_path = missing_runtime_path("drawio");

    let result = DrawioRendererOps::render_drawio_with_runtime_path(
        &DiagramBlock {
            kind,
            source: SIMPLE_DRAWIO_XML.to_string(),
        },
        &missing_path,
        DiagramColorPreset::current(),
    );

    match result {
        DiagramResult::NotInstalled {
            kind, install_path, ..
        } => {
            assert_eq!(kind, "Draw.io");
            assert_eq!(install_path, missing_path);
        }
        other => {
            return Err(test_error(format!(
                "Expected Draw.io NotInstalled, got {other:?}"
            )));
        }
    }
    Ok(())
}

pub(super) fn render_packaged_drawio(
    source: &str,
    preset: &DiagramColorPreset,
) -> TestResult<String> {
    let drawio_js = DrawioRendererOps::find_drawio_js()
        .map_err(std::io::Error::other)?
        .ok_or_else(|| test_error("Packaged Draw.io runtime is unavailable"))?;
    let result = DrawioRendererOps::render_drawio_with_runtime_path(
        &drawio_block(source),
        &drawio_js,
        preset,
    );
    let DiagramResult::Ok(svg) = result else {
        return Err(test_error(format!("Expected Draw.io SVG, got {result:?}")));
    };
    Ok(svg)
}

pub(super) fn assert_connector_pixels(image: &RasterizedSvg, expected_rgb: [u8; 3]) {
    let pixel = |x: usize, y: usize| {
        let offset = (y * image.width as usize + x) * 4;
        &image.rgba[offset..offset + 4]
    };
    // Issue #138 で計測した中央領域は図形と矢先を含まない。
    let mut painted = 0;
    for y in 56..66 {
        for x in 270..360 {
            let rgba = pixel(x, y);
            if rgba[3] > 0 {
                assert_eq!(rgba[..3], expected_rgb, "shaft color at ({x}, {y})");
                painted += 1;
            }
        }
    }
    assert_eq!(painted, 180, "painted pixels in the central shaft");
    // 右向きの矢先は右へ進むほど細くなる。2列とも World の外周より左にある。
    let head_height = |x| (50..72).filter(|&y| pixel(x, y)[3] > 0).count();
    let (base, tip) = (head_height(388), head_height(395));
    assert!(base > tip && tip > 0, "right arrow heights {base}, {tip}");
}

pub(super) fn assert_concrete_svg_paint(svg: &str) -> TestResult<()> {
    let document = roxmltree::Document::parse(svg)?;
    for element in document.descendants().filter(roxmltree::Node::is_element) {
        for name in ["fill", "stroke"] {
            let value = element.attribute(name).unwrap_or_default();
            assert!(!value.contains("--ge-adaptive-fg"), "{name}={value}");
            assert!(!value.contains("--ge-adaptive-bg"), "{name}={value}");
        }
        for declaration in element.attribute("style").unwrap_or_default().split(';') {
            if let Some((name, value)) = declaration.split_once(':')
                && matches!(name.trim(), "fill" | "stroke")
            {
                assert!(!value.contains("--ge-adaptive-fg"), "{declaration}");
                assert!(!value.contains("--ge-adaptive-bg"), "{declaration}");
            }
        }
    }
    Ok(())
}
