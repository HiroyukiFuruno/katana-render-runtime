use katana_render_runtime::markdown::color_preset::DiagramColorPreset;
use katana_render_runtime::markdown::drawio_renderer::{DRAWIO_JS_CHECKSUM, DrawioRendererOps};
use katana_render_runtime::markdown::svg_rasterize::{RasterizedSvg, SvgRasterizeOps};
use katana_render_runtime::markdown::{DiagramBlock, DiagramKind, DiagramResult};
use std::path::{Path, PathBuf};
#[path = "support/katana_transfer.rs"]
mod katana_transfer;
use katana_transfer::{TestResult, env_guard, missing_runtime_path, test_error};
#[path = "support/katana_env_override.rs"]
mod katana_env_override;
use katana_env_override::EnvOverride;
#[path = "support/drawio_fixture.rs"]
mod drawio_fixture;
use drawio_fixture::SIMPLE_DRAWIO_XML;
use sha2::{Digest, Sha256};
use std::thread;

#[test]
fn returns_not_installed_without_drawio_js() -> TestResult<()> {
    let missing_path = missing_runtime_path("drawio");

    let result = DrawioRendererOps::render_drawio_with_runtime_path(
        &drawio_block(SIMPLE_DRAWIO_XML),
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

#[test]
fn resolve_drawio_js_prefers_env_var() -> TestResult<()> {
    let _guard = env_guard()?;
    let custom_path = PathBuf::from("/custom/drawio.min.js");
    let _env = EnvOverride::set("DRAWIO_JS", &custom_path);

    let path = DrawioRendererOps::resolve_drawio_js().map_err(std::io::Error::other)?;

    assert_eq!(path, custom_path);
    Ok(())
}

#[test]
fn invalid_drawio_javascript_does_not_fallback_to_native_svg() -> TestResult<()> {
    let invalid_runtime = InvalidRuntimeFile::create()?;

    let result = DrawioRendererOps::render_drawio_with_runtime_path(
        &drawio_block(SIMPLE_DRAWIO_XML),
        invalid_runtime.path(),
        DiagramColorPreset::current(),
    );

    assert!(matches!(result, DiagramResult::Err { .. }));
    Ok(())
}

#[test]
fn packaged_drawio_runtime_renders_svg() -> TestResult<()> {
    let _guard = env_guard()?;
    let drawio_js = DrawioRendererOps::find_drawio_js()
        .map_err(std::io::Error::other)?
        .ok_or_else(|| test_error("Packaged Draw.io runtime is unavailable"))?;
    let runtime_bytes = std::fs::read(&drawio_js)?;
    let runtime_checksum = Sha256::digest(&runtime_bytes)
        .iter()
        .map(|byte| format!("{byte:02x}"))
        .collect::<String>();
    assert_eq!(runtime_checksum, DRAWIO_JS_CHECKSUM);

    let result = DrawioRendererOps::render_drawio_with_runtime_path(
        &drawio_block(SIMPLE_DRAWIO_XML),
        &drawio_js,
        DiagramColorPreset::current(),
    );

    let DiagramResult::Ok(svg) = result else {
        return Err(test_error(format!("Expected Draw.io SVG, got {result:?}")));
    };
    assert!(svg.contains("<svg"));
    assert!(svg.contains("Box A"));
    Ok(())
}

#[test]
fn concurrent_drawio_renders_without_drawio_js() -> TestResult<()> {
    let missing_path = missing_runtime_path("drawio-concurrent");

    let handles = (0..3)
        .map(|index| {
            let runtime_path = missing_path.clone();
            thread::spawn(move || {
                let source = SIMPLE_DRAWIO_XML.replace("test", &format!("test-{index}"));
                let result = DrawioRendererOps::render_drawio_with_runtime_path(
                    &drawio_block(&source),
                    &runtime_path,
                    DiagramColorPreset::current(),
                );
                assert!(matches!(result, DiagramResult::NotInstalled { .. }));
            })
        })
        .collect::<Vec<_>>();

    for handle in handles {
        match handle.join() {
            Ok(()) => {}
            Err(_) => return Err(test_error("Draw.io render thread panicked")),
        }
    }
    Ok(())
}

fn drawio_block(source: &str) -> DiagramBlock {
    DiagramBlock {
        kind: DiagramKind::DrawIo,
        source: source.to_string(),
    }
}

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

fn render_packaged_drawio(source: &str, preset: &DiagramColorPreset) -> TestResult<String> {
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

fn assert_connector_pixels(image: &RasterizedSvg, expected_rgb: [u8; 3]) {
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

fn assert_concrete_svg_paint(svg: &str) -> TestResult<()> {
    let document = roxmltree::Document::parse(svg)?;
    for element in document.descendants().filter(roxmltree::Node::is_element) {
        for name in ["fill", "stroke"] {
            let value = element.attribute(name).unwrap_or_default();
            assert!(!value.contains("--ge-adaptive-fg"), "{name}={value}");
        }
        for declaration in element.attribute("style").unwrap_or_default().split(';') {
            if let Some((name, value)) = declaration.split_once(':')
                && matches!(name.trim(), "fill" | "stroke")
            {
                assert!(!value.contains("--ge-adaptive-fg"), "{declaration}");
            }
        }
    }
    Ok(())
}

const INVALID_DRAWIO_JAVASCRIPT: &str = "function (";

struct InvalidRuntimeFile {
    path: PathBuf,
}

impl InvalidRuntimeFile {
    fn create() -> Result<Self, std::io::Error> {
        let path = std::env::temp_dir().join(format!(
            "kdr-drawio-invalid-runtime-{}.js",
            std::process::id()
        ));
        std::fs::write(&path, INVALID_DRAWIO_JAVASCRIPT)?;
        Ok(Self { path })
    }

    fn path(&self) -> &Path {
        &self.path
    }
}

impl Drop for InvalidRuntimeFile {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.path);
    }
}
