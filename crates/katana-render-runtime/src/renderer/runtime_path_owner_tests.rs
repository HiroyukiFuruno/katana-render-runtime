use super::*;

#[test]
fn bundled_renderers_use_packaged_resources_even_when_path_is_missing()
-> Result<(), Box<dyn std::error::Error>> {
    for (kind, source) in renderer_resource_cases() {
        let (_, renderer) = RuntimePathResolver::resolve_renderer(kind, None, None)?;
        let output = renderer.render(&renderer_input(kind, source))?;
        assert!(output.svg.contains("<svg"), "{kind:?}");
        assert!(output.diagnostics.errors.is_empty(), "{kind:?}");
    }
    Ok(())
}

#[test]
fn external_renderers_report_the_missing_resource_for_each_kind()
-> Result<(), Box<dyn std::error::Error>> {
    let directory = tempfile::tempdir()?;
    let missing = directory.path().join("missing-runtime.js");
    for (kind, source) in renderer_resource_cases() {
        assert_missing_resource_at_resolved_path(kind, source, &missing)?;
    }
    Ok(())
}

#[test]
fn malformed_external_mermaid_bundle_reports_a_read_error() -> Result<(), Box<dyn std::error::Error>>
{
    let directory = tempfile::tempdir()?;
    let path = directory.path().join("mermaid.js");
    std::fs::write(&path, [0xff])?;
    let (_, renderer) =
        RuntimePathResolver::resolve_renderer(DiagramKind::Mermaid, Some(path), None)?;
    assert!(
        matches!(renderer.render(&renderer_input(DiagramKind::Mermaid, "graph TD\nA-->B")),
        Err(RenderError::Runtime(message)) if message.starts_with("Failed to read Mermaid.js bundle:"))
    );
    Ok(())
}

#[test]
fn empty_javascript_overrides_are_rejected_for_each_runtime()
-> Result<(), Box<dyn std::error::Error>> {
    const CHILD: &str = "KRR_TEST_RUNTIME_PATH_RESOLVER_EMPTY_CHILD";
    if std::env::var_os(CHILD).is_some() {
        for (kind, variable) in javascript_override_cases() {
            let result = RuntimePathResolver::resolve(kind, None);
            assert!(matches!(result,
                Err(RenderError::RuntimeResolution(message)) if message == format!("{variable} is empty")));
        }
        return Ok(());
    }
    let mut command = ProcessService::create_command(std::env::current_exe()?);
    command.args(["--exact", "renderer::runtime_path::tests::owner_tests::empty_javascript_overrides_are_rejected_for_each_runtime", "--nocapture"])
        .env(CHILD, "1");
    for (_, variable) in javascript_override_cases() {
        command.env(variable, "");
    }
    let output = command.output()?;
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stdout)
    );
    Ok(())
}

#[test]
fn public_runtime_resolver_validates_environment_in_an_isolated_process()
-> Result<(), Box<dyn std::error::Error>> {
    const CHILD: &str = "KRR_TEST_RUNTIME_PATH_RESOLVER_CHILD";
    const VERIFIED: &str = "runtime override contracts verified";
    if std::env::var_os(CHILD).is_some() {
        assert_public_runtime_override_contracts()?;
        println!("{VERIFIED}");
        return Ok(());
    }
    let mut command = ProcessService::create_command(std::env::current_exe()?);
    command.args(["--exact", "renderer::runtime_path::tests::owner_tests::public_runtime_resolver_validates_environment_in_an_isolated_process", "--nocapture"])
        .env(CHILD, "1");
    for (_, variable) in javascript_override_cases() {
        command.env(variable, "");
    }
    let output = command.output()?;
    let report = String::from_utf8_lossy(&output.stdout);
    assert!(
        output.status.success() && report.contains(VERIFIED),
        "{report}"
    );
    Ok(())
}

fn assert_public_runtime_override_contracts() -> Result<(), Box<dyn std::error::Error>> {
    for (kind, variable) in javascript_override_cases() {
        let result = RuntimePathResolver::resolve(kind, None);
        assert!(matches!(result,
            Err(RenderError::RuntimeResolution(message)) if message == format!("{variable} is empty")));
        let explicit = PathBuf::from(format!("{variable}.js"));
        assert_eq!(
            RuntimePathResolver::resolve(kind, Some(explicit.clone()))?,
            explicit
        );
    }
    Ok(())
}

fn assert_missing_resource_at_resolved_path(
    kind: DiagramKind,
    source: &str,
    missing: &std::path::Path,
) -> Result<(), Box<dyn std::error::Error>> {
    let (resolved, renderer) =
        RuntimePathResolver::resolve_renderer(kind, Some(missing.to_path_buf()), None)?;
    assert_eq!(resolved.as_path(), missing);
    let result = renderer.render(&renderer_input(kind, source));
    match kind {
        DiagramKind::Drawio | DiagramKind::Mermaid => {
            let expected_name = if kind == DiagramKind::Drawio {
                "Draw.io"
            } else {
                "Mermaid"
            };
            assert!(matches!(result,
                Err(RenderError::NotInstalled { kind, install_path, .. })
                    if kind == expected_name && install_path.as_path() == missing));
        }
        DiagramKind::MathJax => {
            return verify_mathjax_error(result?, source);
        }
        DiagramKind::PlantUml => return Err("unexpected external renderer case".into()),
    }
    Ok(())
}

fn verify_mathjax_error(
    output: katana_render_contract::RenderOutput,
    source: &str,
) -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(output.svg, source);
    assert_eq!(output.diagnostics.errors.len(), 1);
    assert!(output.diagnostics.errors[0].contains("MathJax runtime asset is not installed"));
    Ok(())
}

fn renderer_resource_cases() -> impl Iterator<Item = (DiagramKind, &'static str)> {
    [
        (DiagramKind::Mermaid, "graph TD\nA-->B"),
        (DiagramKind::MathJax, "x + 1"),
        (DiagramKind::Drawio, r#"<mxGraphModel><root><mxCell id="cell" value="Label" style="text;html=1;" vertex="1"><mxGeometry x="0" y="0" width="80" height="30" as="geometry"/></mxCell></root></mxGraphModel>"#),
    ].into_iter()
}
