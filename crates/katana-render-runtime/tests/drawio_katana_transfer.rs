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
#[path = "support/drawio_render_assertions.rs"]
mod drawio_render_assertions;
use drawio_render_assertions::{
    assert_concrete_svg_paint, assert_connector_pixels, assert_missing_drawio_runtime,
    render_packaged_drawio,
};

#[test]
fn returns_not_installed_without_drawio_js() -> TestResult<()> {
    assert_missing_drawio_runtime(DiagramKind::DrawIo)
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

#[path = "drawio_katana_transfer_render_tests.rs"]
mod render_tests;
#[path = "drawio_katana_transfer_resource_tests.rs"]
mod resource_tests;
#[path = "drawio_katana_transfer_rich_geometry_tests.rs"]
mod rich_geometry_tests;

#[rstest::rstest]
#[case::light(DiagramColorPreset::light(), "#ffffff", [255, 255, 255])]
#[case::dark(DiagramColorPreset::dark(), "#121212", [18, 18, 18])]
fn packaged_drawio_adaptive_background_uses_official_paint(
    #[case] preset: &DiagramColorPreset,
    #[case] expected_fill: &str,
    #[case] expected_rgb: [u8; 3],
) -> TestResult<()> {
    let _guard = env_guard()?;
    let source = r##"<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>
      <mxCell id="2" style="whiteSpace=wrap;html=1;" vertex="1" parent="1">
        <mxGeometry x="10" y="10" width="100" height="40" as="geometry"/>
      </mxCell></root></mxGraphModel>"##;
    let svg = render_packaged_drawio(source, preset)?;
    assert_concrete_svg_paint(&svg)?;
    let document = roxmltree::Document::parse(&svg)?;
    assert!(document.descendants().any(|element| {
        element.has_tag_name("rect") && element.attribute("fill") == Some(expected_fill)
    }));
    let image = SvgRasterizeOps::rasterize_svg(&svg, 1.0)?;
    let center = ((image.height / 2 * image.width + image.width / 2) * 4) as usize;
    assert_eq!(image.rgba[center..center + 3], expected_rgb);
    assert_eq!(image.rgba[center + 3], 255);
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
