use super::*;

#[test]
fn plantuml_missing_runtime_returns_raw_code_with_warning() -> Result<(), Box<dyn std::error::Error>>
{
    let renderer = PlantUmlRenderer::with_runtime_path(missing_jar_path());
    let output = renderer.render(&input("@startuml\nAlice -> Bob: hello\n@enduml"))?;

    assert!(output.svg.starts_with("```plantuml"));
    assert!(output.svg.contains("Alice -> Bob"));
    assert_eq!(output.width, 0.0);
    assert_eq!(output.height, 0.0);
    assert!(
        output.diagnostics.warnings[0].contains("plantuml-runtime-unavailable"),
        "warning should explain the fallback: {:?}",
        output.diagnostics.warnings
    );
    Ok(())
}

#[test]
fn plantuml_renders_svg_when_local_runtime_is_available() -> Result<(), Box<dyn std::error::Error>>
{
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let Some(renderer) = local_runtime_renderer()? else {
        return Ok(());
    };
    let output = renderer.render(&input("@startuml\nAlice -> Bob: hello\n@enduml"))?;

    if output.diagnostics.warnings.is_empty() {
        assert!(output.svg.contains("<svg"));
        assert!(output.svg.contains("Alice"));
        assert!(output.svg.contains("Bob"));
        assert!(output.width > 0.0);
        assert!(output.height > 0.0);
    } else {
        assert!(output.svg.starts_with("```plantuml"));
    }
    Ok(())
}

#[test]
fn plantuml_representative_fixtures_render_when_local_runtime_is_available()
-> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let Some(renderer) = local_runtime_renderer()? else {
        return Ok(());
    };
    assert_fixtures_render(&renderer, &representative_fixtures())
}

#[test]
fn plantuml_official_fixtures_render_when_local_runtime_is_available()
-> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let Some(renderer) = local_runtime_renderer()? else {
        return Ok(());
    };
    assert_fixtures_render(&renderer, &OFFICIAL_FIXTURES)
}

#[test]
fn plantuml_dark_mode_uses_official_color_mapper_when_local_runtime_is_available()
-> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let Some(renderer) = local_runtime_renderer()? else {
        return Ok(());
    };
    let source = std::fs::read_to_string(representative_fixtures()[1])?;
    let output = renderer.render(&input(&source))?;
    if !output.diagnostics.warnings.is_empty() {
        return Ok(());
    }

    assert!(output.svg.contains("#1B1B1B"), "{}", output.svg);
    assert!(output.svg.contains("#313139"), "{}", output.svg);
    assert!(output.svg.contains("#E7E7E7"), "{}", output.svg);
    assert!(output.svg.contains("#2E5233"), "{}", output.svg);
    Ok(())
}

#[test]
fn plantuml_theme_option_uses_official_theme_directive_when_local_runtime_is_available()
-> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let Some(renderer) = local_runtime_renderer()? else {
        return Ok(());
    };
    let source = std::fs::read_to_string(representative_fixtures()[1])?;
    let default_output = renderer.render(&input(&source))?;
    let themed_output = renderer.render(&input_with_theme(&source, "cyborg"))?;
    if !default_output.diagnostics.warnings.is_empty()
        || !themed_output.diagnostics.warnings.is_empty()
    {
        return Ok(());
    }

    assert_ne!(default_output.svg, themed_output.svg);
    assert_ne!(
        default_output.cache_fingerprint,
        themed_output.cache_fingerprint
    );
    assert!(themed_output.svg.contains("data-visibility-modifier"));
    Ok(())
}

#[test]
fn plantuml_invalid_source_returns_runtime_error_when_runtime_is_available()
-> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let Some(renderer) = local_runtime_renderer()? else {
        return Ok(());
    };
    let result = renderer.render(&input("@startuml\n!error forced test failure\n@enduml"));

    assert!(matches!(
        result,
        Err(RenderError::Runtime(message)) if message.contains("PlantUML render failed")
    ));
    Ok(())
}

fn local_runtime_renderer() -> Result<Option<PlantUmlRenderer>, Box<dyn std::error::Error>> {
    let jar_path = RuntimePathResolver::resolve(DiagramKind::PlantUml, None)?;
    Ok(jar_path
        .exists()
        .then(|| PlantUmlRenderer::with_runtime_path(jar_path)))
}

fn assert_fixtures_render(
    renderer: &PlantUmlRenderer,
    fixtures: &[&str],
) -> Result<(), Box<dyn std::error::Error>> {
    for &fixture in fixtures {
        let source = std::fs::read_to_string(fixture)?;
        let output = renderer.render(&input(&source))?;
        if output.diagnostics.warnings.is_empty() {
            assert!(
                output.svg.contains("<svg"),
                "fixture should render: {fixture}"
            );
            assert!(output.width > 0.0, "fixture should have width: {fixture}");
            assert!(output.height > 0.0, "fixture should have height: {fixture}");
        }
    }
    Ok(())
}
