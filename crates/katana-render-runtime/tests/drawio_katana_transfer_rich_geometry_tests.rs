use super::*;

#[test]
fn packaged_drawio_preserves_rich_title_and_multiline_label_geometry() -> TestResult<()> {
    let _guard = env_guard()?;
    let source =
        include_str!("../../../tests/fixtures/drawio/official/templates/business/swot_3.drawio");
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    assert!(image.width > 0 && image.height > 0);
    // WHY: 独立Chromeの寸法はmacOS Helveticaの実測値。
    #[cfg(target_os = "macos")]
    assert_eq!((image.width, image.height), (720, 744));
    let doc = roxmltree::Document::parse(&svg)?;
    for id in ["582", "583", "584", "585", "595"] {
        assert!(
            doc.descendants().any(|node| {
                node.attribute("data-katana-native-rich-label") == Some("true")
                    && node
                        .ancestors()
                        .any(|group| group.attribute("data-cell-id") == Some(id))
            }),
            "native rich label {id} missing"
        );
    }
    Ok(())
}

#[rstest::rstest]
// WHY: Linuxの公式Chromeとの比較は99.79075点・寸法一致で、左端の差はアンチエイリアスの5画素。
#[case::rich_inline_fallback(
    include_str!("../../../tests/fixtures/drawio/official/blog/concept-maps.drawio"),
    (924, 638),
    1
)]
#[case::disabled_page_infographic(
    include_str!("../../../tests/fixtures/drawio/official/blog/feature-flag-incremental-rollout.drawio"),
    (753, 251),
    0
)]
#[case::infographic_origin(
    include_str!("../../../tests/fixtures/drawio/official/templates/infographic/t-chart-infographic.drawio"),
    (1442, 565),
    0
)]
#[case::watermark_origin(
    include_str!("../../../tests/fixtures/drawio/official/blog/watermark-three-examples.drawio"),
    (1103, 687),
    0
)]
// WHY: 独立Chromeの実描画では左端のインクがmacOSでx=0、Windowsでx=1に現れる。
#[case::use_case_origin(
    include_str!("../../../tests/fixtures/drawio/official/examples/uml-use-case-example.drawio"),
    (1120, 601),
    1
)]
fn packaged_drawio_keeps_complete_export_bounds(
    #[case] source: &str,
    #[case] expected: (u32, u32),
    #[case] maximum_left_margin: usize,
) -> TestResult<()> {
    let image = verify_export_size(source, expected)?;
    assert!(
        image
            .rgba
            .as_chunks::<4>()
            .0
            .iter()
            .take(image.width as usize)
            .any(|pixel| pixel[3] > 0)
    );
    let first_ink_column = image
        .rgba
        .as_chunks::<4>()
        .0
        .iter()
        .enumerate()
        .filter(|(_, pixel)| pixel[3] > 0)
        .map(|(index, _)| index % image.width as usize)
        .min();
    assert!(first_ink_column.is_some_and(|column| column <= maximum_left_margin));
    Ok(())
}

#[test]
fn packaged_drawio_resolves_explicit_adaptive_html_text_color() -> TestResult<()> {
    let _guard = env_guard()?;
    let source =
        include_str!("../../../tests/fixtures/drawio/official/blog/sankey-diagrams.drawio");
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let document = roxmltree::Document::parse(&svg)?;
    let label = document
        .descendants()
        .find(|node| {
            node.has_tag_name("text")
                && node.text() == Some("Boiler")
                && node.ancestors().any(|ancestor| {
                    ancestor.attribute("data-katana-native-rich-label") == Some("true")
                })
        })
        .ok_or("native Boiler label missing")?;
    assert_eq!(label.attribute("fill"), Some("#ffce9f"));
    Ok(())
}

#[cfg(target_os = "macos")]
#[test]
fn packaged_drawio_inherits_html_line_height_before_export() -> TestResult<()> {
    let _guard = env_guard()?;
    let source =
        include_str!("../../../tests/fixtures/drawio/official/templates/education/t_4.drawio");
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    // WHY: 公式Chromeの先頭横罫線はraw y=222。最上部のHTML line-height差は図全体をずらす。
    let offset = (222 * image.width as usize + 30) * 4;
    assert_eq!(&image.rgba[offset..offset + 4], &[255, 255, 255, 255]);
    Ok(())
}

#[rstest::rstest]
#[case::data_flow(
    include_str!("../../../tests/fixtures/drawio/official/blog/data-flow.drawio"),
    (1151, 635)
)]
#[case::home_lab(
    include_str!("../../../tests/fixtures/drawio/official/blog/home-lab-example.drawio"),
    (1372, 787)
)]
fn packaged_drawio_keeps_multipage_graph_export_size(
    #[case] source: &str,
    #[case] expected: (u32, u32),
) -> TestResult<()> {
    let image = verify_export_size(source, expected)?;
    assert!(image.width > 0 && image.height > 0);
    Ok(())
}

fn verify_export_size(source: &str, expected: (u32, u32)) -> TestResult<RasterizedSvg> {
    let _guard = env_guard()?;
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    if cfg!(target_os = "macos") {
        assert_eq!((image.width, image.height), expected);
    }
    Ok(image)
}
