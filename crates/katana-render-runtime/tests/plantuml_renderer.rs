#[path = "mixed_renderer/env_override.rs"]
mod test_env_override;
use test_env_override::EnvOverride;

use katana_render_runtime::{
    DiagramKind, PLANTUML_DOWNLOAD_URL, PLANTUML_JAR_CHECKSUM, PLANTUML_JAR_VERSION,
    PlantUmlRenderer, PlantUmlThemeCatalog, RenderConfig, RenderContext, RenderError, RenderInput,
    RenderPolicy, Renderer, RuntimePathResolver,
};

const OFFICIAL_FIXTURES: [&str; 9] = [
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/01-sequence.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/02-use-case.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/03-class.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/04-object.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/05-activity.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/06-component.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/07-deployment.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/08-state.puml"
    ),
    concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../tests/fixtures/plantuml/official/09-timing.puml"
    ),
];
static PLANTUML_ENV_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

#[path = "plantuml_renderer/assets_and_cache.rs"]
mod assets_and_cache;
#[path = "plantuml_renderer/rendering.rs"]
mod rendering;

fn missing_jar_path() -> std::path::PathBuf {
    std::env::temp_dir().join(format!("kdr-missing-plantuml-{}.jar", std::process::id()))
}

fn representative_fixtures() -> [&'static str; 3] {
    [
        concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/../../tests/fixtures/plantuml/representative/01-sequence.puml"
        ),
        concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/../../tests/fixtures/plantuml/representative/02-class.puml"
        ),
        concat!(
            env!("CARGO_MANIFEST_DIR"),
            "/../../tests/fixtures/plantuml/representative/03-activity.puml"
        ),
    ]
}

fn input(source: &str) -> RenderInput {
    RenderInput {
        kind: DiagramKind::PlantUml,
        source: source.to_string(),
        config: RenderConfig::default(),
        policy: RenderPolicy::default(),
        context: RenderContext::default(),
    }
}

fn input_with_theme(source: &str, theme: &str) -> RenderInput {
    input_with_vendor_config(
        source,
        serde_json::json!({
            "plantuml_theme": theme,
        }),
    )
}

fn input_with_vendor_config(source: &str, vendor_config: serde_json::Value) -> RenderInput {
    RenderInput {
        kind: DiagramKind::PlantUml,
        source: source.to_string(),
        config: RenderConfig { vendor_config },
        policy: RenderPolicy::default(),
        context: RenderContext::default(),
    }
}
