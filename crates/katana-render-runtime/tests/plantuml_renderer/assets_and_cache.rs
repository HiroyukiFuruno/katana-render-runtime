use super::*;

#[test]
fn plantuml_api_exposes_available_theme_names() {
    let renderer_themes = PlantUmlRenderer::available_themes();

    assert_eq!(renderer_themes, PlantUmlThemeCatalog::names());
    assert!(renderer_themes.contains(&"cyborg"));
    assert!(renderer_themes.contains(&"black-knight"));
    assert!(renderer_themes.contains(&"spacelab"));
}

#[test]
fn plantuml_api_exposes_runtime_asset_metadata() {
    assert_eq!(PLANTUML_JAR_CHECKSUM.len(), 64);
    assert!(PLANTUML_DOWNLOAD_URL.contains(PLANTUML_JAR_VERSION));
}

#[test]
fn plantuml_cache_dir_resolves_versioned_runtime_path() -> Result<(), Box<dyn std::error::Error>> {
    let cache_dir =
        std::env::temp_dir().join(format!("krr-plantuml-cache-dir-{}", std::process::id()));

    let path = RuntimePathResolver::resolve_with_plantuml_cache_dir(
        DiagramKind::PlantUml,
        None,
        Some(cache_dir.clone()),
    )?;

    assert_eq!(
        path,
        cache_dir.join(PLANTUML_JAR_VERSION).join("plantuml.jar")
    );
    Ok(())
}

#[test]
fn plantuml_cache_env_fallback_is_publicly_resolvable() -> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let cache_dir =
        std::env::temp_dir().join(format!("krr-plantuml-kdr-cache-{}", std::process::id()));
    let _krr_cache = EnvOverride::unset("KRR_PLANTUML_CACHE_DIR");
    let _kdr_cache = EnvOverride::set("KDR_PLANTUML_CACHE_DIR", cache_dir.as_os_str());

    let path = RuntimePathResolver::resolve(DiagramKind::PlantUml, None)?;

    assert_eq!(
        path,
        cache_dir.join(PLANTUML_JAR_VERSION).join("plantuml.jar")
    );
    Ok(())
}

#[test]
fn plantuml_default_cache_path_falls_back_without_home_environment()
-> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let _krr_cache = EnvOverride::unset("KRR_PLANTUML_CACHE_DIR");
    let _kdr_cache = EnvOverride::unset("KDR_PLANTUML_CACHE_DIR");
    let _home = EnvOverride::unset("HOME");
    let _user_profile = EnvOverride::unset("USERPROFILE");
    #[cfg(target_os = "windows")]
    let _local_app_data = EnvOverride::unset("LOCALAPPDATA");
    #[cfg(not(any(target_os = "macos", target_os = "windows")))]
    let _xdg_cache_home = EnvOverride::unset("XDG_CACHE_HOME");

    let path = RuntimePathResolver::resolve(DiagramKind::PlantUml, None)?;

    assert!(path.starts_with(std::env::temp_dir()), "{}", path.display());
    assert!(path.ends_with(format!("krr/plantuml/{PLANTUML_JAR_VERSION}/plantuml.jar")));
    Ok(())
}

#[test]
fn plantuml_empty_source_returns_empty_output() -> Result<(), Box<dyn std::error::Error>> {
    let renderer = PlantUmlRenderer::with_runtime_path(missing_jar_path());
    let output = renderer.render(&input(""))?;

    assert_eq!(output.svg, "");
    assert_eq!(output.width, 0.0);
    assert_eq!(output.height, 0.0);
    Ok(())
}

#[test]
fn plantuml_rejects_non_object_vendor_config() {
    let renderer = PlantUmlRenderer::with_runtime_path(missing_jar_path());
    let result = renderer.render(&input_with_vendor_config(
        "@startuml\nAlice -> Bob\n@enduml",
        serde_json::json!("not an object"),
    ));

    assert!(matches!(
        result,
        Err(RenderError::Runtime(error)) if error.contains("invalid PlantUML config")
    ));
}

#[test]
fn plantuml_cache_dir_option_uses_configured_cache() -> Result<(), Box<dyn std::error::Error>> {
    let _guard = PLANTUML_ENV_LOCK.lock()?;
    let _krr_jar = EnvOverride::unset("KRR_PLANTUML_JAR");
    let _kdr_jar = EnvOverride::unset("KDR_PLANTUML_JAR");
    let _plantuml_jar = EnvOverride::unset("PLANTUML_JAR");
    let _krr_cache = EnvOverride::unset("KRR_PLANTUML_CACHE_DIR");
    let _kdr_cache = EnvOverride::unset("KDR_PLANTUML_CACHE_DIR");
    let cache_dir = write_invalid_cache_jar("krr-plantuml-option-cache")?;
    let renderer = PlantUmlRenderer::with_runtime_path(RuntimePathResolver::resolve(
        DiagramKind::PlantUml,
        None,
    )?);

    let output = renderer.render(&input_with_vendor_config(
        "@startuml\nAlice -> Bob\n@enduml",
        serde_json::json!({ "plantuml_cache_dir": cache_dir.clone() }),
    ))?;
    let _ = std::fs::remove_dir_all(&cache_dir);

    assert!(output.svg.starts_with("```plantuml"));
    assert!(
        output
            .diagnostics
            .warnings
            .iter()
            .any(|warning| warning.contains("checksum mismatch"))
    );
    Ok(())
}

fn write_invalid_cache_jar(prefix: &str) -> Result<std::path::PathBuf, Box<dyn std::error::Error>> {
    let cache_dir = std::env::temp_dir().join(format!("{prefix}-{}", std::process::id()));
    let cache_jar = cache_dir.join(PLANTUML_JAR_VERSION).join("plantuml.jar");
    let Some(parent) = cache_jar.parent() else {
        return Err("cache jar path has no parent".into());
    };
    std::fs::create_dir_all(parent)?;
    std::fs::write(&cache_jar, b"invalid plantuml jar")?;
    Ok(cache_dir)
}
