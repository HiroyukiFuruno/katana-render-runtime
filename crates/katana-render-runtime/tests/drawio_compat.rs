use katana_render_runtime::markdown::color_preset::DiagramColorPreset;
use katana_render_runtime::markdown::drawio_renderer::DrawioRendererOps;
use katana_render_runtime::markdown::{DiagramBlock, DiagramKind, DiagramResult};

#[test]
fn drawio_compat_exposes_default_install_path() {
    assert_eq!(
        DrawioRendererOps::default_install_path(),
        katana_render_drawio::markdown::drawio_renderer::DrawioRendererOps::default_install_path()
    );
}

#[test]
fn drawio_compat_resolve_and_find_use_one_public_path() -> Result<(), Box<dyn std::error::Error>> {
    let resolved = DrawioRendererOps::resolve_drawio_js()?;
    let found = DrawioRendererOps::find_drawio_js()?;
    assert_eq!(found, resolved.try_exists()?.then_some(resolved));
    Ok(())
}

#[test]
fn drawio_compat_converts_all_krr_kinds_and_preserves_missing_path()
-> Result<(), Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let missing = directory.path().join("missing.js");
    for kind in [
        DiagramKind::Mermaid,
        DiagramKind::DrawIo,
        DiagramKind::PlantUml,
        DiagramKind::MathJax,
    ] {
        let result = DrawioRendererOps::render_drawio_with_runtime_path(
            &DiagramBlock {
                kind,
                source: "<mxGraphModel><root /></mxGraphModel>".into(),
            },
            &missing,
            DiagramColorPreset::current(),
        );
        match result {
            DiagramResult::NotInstalled {
                kind, install_path, ..
            } => {
                assert_eq!(kind, "Draw.io");
                assert_eq!(install_path, missing);
            }
            other => return Err(format!("expected missing Draw.io runtime, got {other:?}").into()),
        }
    }
    Ok(())
}
