use super::*;

#[rstest::rstest]
#[case::light_default(DiagramColorPreset::light(), "", [0, 0, 0])]
#[case::dark_default(DiagramColorPreset::dark(), "", [255, 255, 255])]
#[case::light_explicit_red(DiagramColorPreset::light(), "strokeColor=#ff0000;", [255, 0, 0])]
fn packaged_drawio_connector_paints_shaft_and_right_arrow(
    #[case] preset: &DiagramColorPreset,
    #[case] stroke_style: &str,
    #[case] expected_rgb: [u8; 3],
) -> TestResult<()> {
    let _guard = env_guard()?;
    let source = include_str!("support/drawio_issue_138.xml").replace(
        "edgeStyle=orthogonalEdgeStyle;",
        &format!("edgeStyle=orthogonalEdgeStyle;{stroke_style}"),
    );
    let svg = render_packaged_drawio(&source, preset)?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 2.0)?;
    assert_eq!((image.width, image.height), (642, 122));
    assert_connector_pixels(&image, expected_rgb);
    assert_concrete_svg_paint(&svg)
}

#[rstest::rstest]
#[case::light(DiagramColorPreset::light(), "#000000")]
#[case::dark(DiagramColorPreset::dark(), "#ffffff")]
fn packaged_drawio_stencil_uses_exact_adaptive_stroke(
    #[case] preset: &DiagramColorPreset,
    #[case] expected_stroke: &str,
) -> TestResult<()> {
    let _guard = env_guard()?;
    let source = r##"<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>
      <mxCell id="2" style="shape=mxgraph.floorplan.wall;fillColor=#000000;strokeWidth=1;"
        vertex="1" parent="1"><mxGeometry x="10" y="10" width="100" height="10" as="geometry"/>
      </mxCell></root></mxGraphModel>"##;
    let svg = render_packaged_drawio(source, preset)?;
    assert_concrete_svg_paint(&svg)?;
    let document = roxmltree::Document::parse(&svg)?;
    assert!(document.descendants().any(|element| {
        element.has_attribute("data-katana-light-dark-stroke")
            && element.attribute("stroke") == Some(expected_stroke)
    }));
    Ok(())
}

#[rstest::rstest]
#[case::current("https://app.diagrams.net/images/drawlogo48.png")]
#[case::retired("http://www.jgraph.com/assets/img/drawlogo32.png")]
fn packaged_drawio_resolves_html_label_images(#[case] url: &str) -> TestResult<()> {
    let _guard = env_guard()?;
    let source = format!(
        r#"<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="2" value="&lt;img src=&quot;{url}&quot; width=&quot;32&quot; height=&quot;32&quot;/&gt;" style="text;html=1;strokeColor=none;fillColor=none;" vertex="1" parent="1"><mxGeometry width="50" height="50" as="geometry"/></mxCell></root></mxGraphModel>"#
    );
    let svg = render_packaged_drawio(&source, DiagramColorPreset::dark())?;
    assert!(svg.contains("data:image/png;base64,"));
    let document = roxmltree::Document::parse(&svg)?;
    let image_nodes = document
        .descendants()
        .filter(|node| node.has_tag_name("image") || node.has_tag_name("img"))
        .map(|node| {
            (
                node.tag_name().name(),
                node.attribute("x"),
                node.attribute("y"),
                node.attribute("width"),
                node.attribute("height"),
                node.ancestors()
                    .filter_map(|ancestor| ancestor.attribute("style"))
                    .collect::<Vec<_>>(),
            )
        })
        .collect::<Vec<_>>();
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    assert!(
        image
            .rgba
            .as_chunks::<4>()
            .0
            .iter()
            .any(|pixel| pixel[0] > 200
                && pixel[1] > 60
                && pixel[1] < 200
                && pixel[2] < 80
                && pixel[3] > 0),
        "native dimensions {}x{}, nodes {image_nodes:?}",
        image.width,
        image.height
    );
    Ok(())
}

#[test]
fn packaged_drawio_materializes_linked_background_page_before_rasterizing() -> TestResult<()> {
    let _guard = env_guard()?;
    let source = r##"<mxfile>
      <diagram id="foreground"><mxGraphModel backgroundImage="{&quot;src&quot;:&quot;data:page/id,background&quot;,&quot;width&quot;:100,&quot;height&quot;:100}"><root>
        <mxCell id="0"/><mxCell id="1" parent="0"/>
      </root></mxGraphModel></diagram>
      <diagram id="background"><mxGraphModel><root>
        <mxCell id="0"/><mxCell id="1" parent="0"/>
        <mxCell id="background-rect" value="" style="rounded=0;fillColor=#00ff00;strokeColor=none;" vertex="1" parent="1">
          <mxGeometry x="0" y="0" width="100" height="100" as="geometry"/>
        </mxCell>
      </root></mxGraphModel></diagram>
    </mxfile>"##;
    let svg = render_packaged_drawio(source, DiagramColorPreset::light())?;
    assert!(!svg.contains("data:page/id,"));
    assert!(svg.contains("data:image/svg+xml"));

    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    let green_pixels = image
        .rgba
        .as_chunks::<4>()
        .0
        .iter()
        .filter(|rgba| rgba[0] == 0 && rgba[1] == 255 && rgba[2] == 0 && rgba[3] > 0)
        .count();
    assert!(green_pixels > 0, "linked background page was not painted");
    Ok(())
}

#[test]
fn packaged_drawio_linked_page_keeps_independent_background_color() -> TestResult<()> {
    let _guard = env_guard()?;
    let source =
        include_str!("../../../tests/fixtures/drawio/official/blog/background-page.drawio");
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    let white_pixels = image
        .rgba
        .as_chunks::<4>()
        .0
        .iter()
        .filter(|pixel| **pixel == [255, 255, 255, 255])
        .count();
    /* WHY: 独立した背景ページの白い面は、親のdarkテーマで黒くならない。 */
    assert!(
        white_pixels > 60_000,
        "linked-page white pixels: {white_pixels}"
    );
    Ok(())
}

#[test]
fn packaged_drawio_keeps_non_color_font_size_declaration_unchanged() -> TestResult<()> {
    let _guard = env_guard()?;
    let source = r##"<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>
      <mxCell id="2" value="&lt;div style='font-size:7px'&gt;Label&lt;/div&gt;" style="html=1;fontSize=7;" vertex="1" parent="1">
        <mxGeometry x="10" y="10" width="100" height="40" as="geometry"/>
      </mxCell></root></mxGraphModel>"##;
    let svg = render_packaged_drawio(source, DiagramColorPreset::light())?;
    assert!(svg.contains("font-size: 7px") || svg.contains("font-size:7px"));
    assert!(!svg.contains("light-dark(7px"));
    Ok(())
}

#[test]
fn packaged_drawio_resolves_short_hex_adaptive_backgrounds() -> TestResult<()> {
    let _guard = env_guard()?;
    let source =
        include_str!("../../../tests/fixtures/drawio/official/blog/jtbd-forces-diagram.drawio");
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let document = roxmltree::Document::parse(&svg)?;
    let background = document.descendants().find(|node| {
        node.has_tag_name("rect")
            && node.attribute("width") == Some("490")
            && node.attribute("height") == Some("568")
    });
    assert_eq!(
        background.and_then(|node| node.attribute("fill")),
        Some("#000000")
    );
    assert!(!svg.contains("light-dark(#ddd,"));
    assert!(!svg.contains("light-dark(#eee,"));
    Ok(())
}

#[rstest::rstest]
#[case::multiline_label(include_str!("../../../tests/fixtures/drawio/official/templates/software/ldap_1.drawio"), 542, 357)]
#[case::edge_overflow(include_str!("../../../tests/fixtures/drawio/official/templates/uml/activity_diagram_1.drawio"), 775, 1202)]
#[case::source_bottom_margin(include_str!("../../../tests/fixtures/drawio/official/templates/business/sipoc_diagram.drawio"), 1044, 518)]
#[case::source_left_margin(include_str!("../../../tests/fixtures/drawio/official/templates/uml/sequence_2.drawio"), 581, 402)]
#[case::equivalent_html_fallback(include_str!("../../../tests/fixtures/drawio/official/templates/ibm-cloud/ibm_vpc_architecture.drawio"), 1022, 652)]
#[case::multiline_left_label(include_str!("../../../tests/fixtures/drawio/official/examples/aws-saas-example.drawio"), 755, 691)]
fn packaged_drawio_preserves_official_export_bounds(
    #[case] source: &str,
    #[case] width: u32,
    #[case] height: u32,
) -> TestResult<()> {
    let _guard = env_guard()?;
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    assert!(
        image.width.abs_diff(width) <= 1 && image.height.abs_diff(height) <= 1,
        "official dimensions {width}x{height}, actual {}x{}",
        image.width,
        image.height
    );
    Ok(())
}

#[test]
fn packaged_drawio_renders_er_cardinality_markers() -> TestResult<()> {
    let _guard = env_guard()?;
    let source = include_str!(
        "../../../tests/fixtures/drawio/official/templates/software/database_3.drawio"
    );
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    let header_offset = (10 * image.width as usize + 10) * 4;
    assert_eq!(
        &image.rgba[header_offset..header_offset + 4],
        &[41, 41, 41, 255]
    );
    assert_er_cardinality_paths(source, &svg)?;
    Ok(())
}

fn assert_er_cardinality_paths(source: &str, svg: &str) -> TestResult<()> {
    let document = roxmltree::Document::parse(svg)?;
    let source = roxmltree::Document::parse(source)?;
    let edge_ids = source
        .descendants()
        .filter(|node| {
            node.has_tag_name("mxCell")
                && node.attribute("style").is_some_and(|style| {
                    style.contains("startArrow=ERmandOne") && style.contains("endArrow=ERoneToMany")
                })
        })
        .filter_map(|node| node.attribute("id"))
        .collect::<Vec<_>>();
    assert_eq!(edge_ids.len(), 9);
    for id in edge_ids {
        let paths = document
            .descendants()
            .filter(|node| {
                node.has_tag_name("path")
                    && node
                        .ancestors()
                        .any(|group| group.attribute("data-cell-id") == Some(id))
            })
            .count();
        assert!(
            paths >= 3,
            "ER connector {id} has only {paths} painted paths"
        );
    }
    Ok(())
}

#[test]
fn packaged_drawio_step_analysis_keeps_default_nested_label_text_white() -> TestResult<()> {
    let _guard = env_guard()?;
    let source = include_str!(
        "../../../tests/fixtures/drawio/official/templates/business/step_analysis.drawio"
    );
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let document = roxmltree::Document::parse(&svg)?;
    // WHY: step_analysis の未指定ラベルは公式では白文字であり、adaptive色の解決結果を再変換しない。
    let body = document
        .descendants()
        .find(|element| {
            element.has_tag_name("text")
                && element
                    .text()
                    .is_some_and(|text| text.contains("Lorem ipsum dolor sit amet"))
                && element.ancestors().any(|ancestor| {
                    ancestor.attribute("data-katana-native-rich-label") == Some("true")
                })
        })
        .ok_or("native body text missing")?;
    assert_eq!(body.attribute("fill"), Some("#ffffff"));
    Ok(())
}

#[test]
fn packaged_drawio_keeps_scaled_page_first_paint_row() -> TestResult<()> {
    let _guard = env_guard()?;
    let source = include_str!(
        "../../../tests/fixtures/drawio/official/templates/education/educational_11.drawio"
    );
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    let alpha_at = |x: usize, y: usize| image.rgba[(y * image.width as usize + x) * 4 + 3];
    assert_eq!(alpha_at(45, 152), 0);
    assert_eq!(alpha_at(45, 153), 255);
    Ok(())
}
