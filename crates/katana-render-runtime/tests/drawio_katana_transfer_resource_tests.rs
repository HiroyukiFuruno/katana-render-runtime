use super::*;

#[test]
fn drawio_compat_default_path_matches_owner_asset_path() {
    assert_eq!(
        DrawioRendererOps::default_install_path(),
        katana_render_drawio::markdown::drawio_renderer::DrawioRendererOps::default_install_path(),
    );
}

#[rstest::rstest]
#[case::mermaid(DiagramKind::Mermaid)]
#[case::plantuml(DiagramKind::PlantUml)]
#[case::mathjax(DiagramKind::MathJax)]
fn missing_explicit_drawio_path_preserves_not_installed_for_non_drawio_kinds(
    #[case] kind: DiagramKind,
) -> TestResult<()> {
    assert_missing_drawio_runtime(kind)
}

#[rstest::rstest]
#[case::cdn3("cdn3")]
#[case::cdn0("cdn0")]
fn packaged_drawio_iconfinder_images_use_packaged_data_icons_resource(
    #[case] host: &str,
) -> TestResult<()> {
    let _guard = env_guard()?;
    let source = r#"<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="2" style="shape=image;image=https://cdn3.iconfinder.com/data/icons/user-avatars-1/512/users-3-128.png" vertex="1" parent="1"><mxGeometry width="42" height="42" as="geometry"/></mxCell></root></mxGraphModel>"#;
    let source = source.replace("cdn3.iconfinder.com", &format!("{host}.iconfinder.com"));
    let svg = render_packaged_drawio(&source, DiagramColorPreset::dark())?;
    assert!(svg.contains("data:image/png;base64,"));
    assert!(!svg.contains("iconfinder/data/icons/user-avatars-1/512/users-3-128.png"));
    Ok(())
}

#[test]
fn packaged_drawio_arista_images_use_packaged_library_resource() -> TestResult<()> {
    let _guard = env_guard()?;
    let source = r#"<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="2" style="shape=image;image=https://icons.diagrams.net/assets/arista/1/DCS-7050S-52.svg" vertex="1" parent="1"><mxGeometry width="42" height="42" as="geometry"/></mxCell></root></mxGraphModel>"#;
    let svg = render_packaged_drawio(source, DiagramColorPreset::dark())?;
    assert!(svg.contains("data:image/svg+xml;base64,"));
    assert!(!svg.contains("assets/arista/1/DCS-7050S-52.svg"));
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    assert!(image.rgba.as_chunks::<4>().0.iter().any(|rgba| rgba[3] > 0));
    Ok(())
}
