use super::{Fixture, INPUTS, mermaid_classic_scripts, reject_mutations};

const SCRIPT_SOURCE_INDEX: usize = 0;
const REALM_SOURCE_INDEX: usize = 2;

#[path = "mermaid_classic_scripts_realm_boundary_tests.rs"]
mod realm_boundary_tests;

const SCRIPT_STATEMENT_MUTATIONS: &[(&str, &str, &str)] = &[
    (
        "scripts.push(DiagramRuntimeScript::owned(",
        "let _ = scripts.push(DiagramRuntimeScript::owned(",
        "mermaid-scripts:push",
    ),
    (
        "scripts.push(DiagramRuntimeScript::owned(",
        "scripts.extend(DiagramRuntimeScript::owned(",
        "mermaid-scripts:push",
    ),
    (
        "let mut scripts = vec![",
        "let scripts = vec![",
        "mermaid-scripts:vector-binding",
    ),
    ("vec![", "format![", "mermaid-scripts:vector"),
    (
        "        if uses_zenuml_runtime {",
        "        while uses_zenuml_runtime {",
        "mermaid-scripts:zen-branch",
    ),
];

const SCRIPT_INCLUDE_MUTATIONS: &[(&str, &str, &str)] = &[
    (
        "include_str!(\"../diagram_runtime/generated/mermaid-runtime.min.js\")",
        "concat!(\"../diagram_runtime/generated/mermaid-runtime.min.js\")",
        "mermaid-scripts:include",
    ),
    (
        "const MERMAID_RUNTIME: &str = include_str!(\"../diagram_runtime/generated/mermaid-runtime.min.js\");",
        "const MERMAID_RUNTIME: &str = include_str!(\"../diagram_runtime/generated/mermaid-runtime.min.js\");\nconst MERMAID_RUNTIME: &str = include_str!(\"../diagram_runtime/generated/mermaid-runtime.min.js\");",
        "mermaid-scripts:include-count",
    ),
    (
        "include_str!(\"../diagram_runtime/generated/mermaid-runtime.min.js\")",
        "\"../diagram_runtime/generated/mermaid-runtime.min.js\"",
        "mermaid-scripts:include",
    ),
    (
        "concat!(env!(\"OUT_DIR\"), \"/mermaid-zenuml.min.js\")",
        "\"/mermaid-zenuml.min.js\"",
        "mermaid-scripts:plugin",
    ),
    (
        "\"/mermaid-zenuml.min.js\"",
        "\"/unexpected-mermaid-plugin.js\"",
        "mermaid-scripts:plugin",
    ),
    (
        "env!(\"OUT_DIR\")",
        "\"OUT_DIR\"",
        "mermaid-scripts:plugin-env",
    ),
];

const REALM_STATEMENT_MUTATIONS: &[(&str, &str, &str)] = &[
    (
        "    pub(crate) fn render(scripts: &[DiagramRuntimeScript<'_>]) -> Result<String, String> {\n        Self::ensure_initialized();\n\n        let mut isolate = v8::Isolate::new(Default::default());\n        v8::scope!(let handle_scope, &mut isolate);",
        "    pub(crate) fn render(scripts: &[DiagramRuntimeScript<'_>]) -> Result<String, String> {\n        Self::ensure_initialized();\n\n        let mut isolate = v8::Isolate::new(Default::default());\n        let scope = ();",
        "mermaid-classic-realm:scope-macro",
    ),
    (
        "        Ok(rendered)\n    }",
        "        let _ = rendered;\n    }",
        "mermaid-classic-route:tail",
    ),
    (
        "pub(crate) fn render(scripts: &[DiagramRuntimeScript<'_>]) -> Result<String, String> {\n        Self::ensure_initialized();\n\n        let mut isolate = v8::Isolate::new(Default::default());\n        v8::scope!(let handle_scope, &mut isolate);\n        let context = v8::Context::new(handle_scope, Default::default());\n        let context_scope = &mut v8::ContextScope::new(handle_scope, context);",
        "pub(crate) fn render(scripts: &[DiagramRuntimeScript<'_>]) -> Result<String, String> {\n        Self::ensure_initialized();\n\n        let mut isolate = v8::Isolate::new(Default::default());\n        v8::scope!(let handle_scope, &mut isolate);\n        let context = v8::Context::new(handle_scope, Default::default());\n        let context_scope = &v8::ContextScope::new(handle_scope, context);",
        "mermaid-classic-realm:context-scope",
    ),
    (
        "diagram_geometry_bridge::install(scope)?;",
        "diagram_geometry_bridge::initialize(scope)?;",
        "mermaid-classic-realm:geometry-install",
    ),
    (
        "let mut rendered = String::new();",
        "let mut rendered = String::with_capacity(0);",
        "mermaid-classic-realm",
    ),
    (
        "for script in scripts {",
        "'render_scripts: for script in scripts {",
        "mermaid-classic-realm:loop",
    ),
    (
        "code: Cow::Borrowed(code),",
        "bytes: Cow::Borrowed(code),",
        "mermaid-classic-realm:constructor",
    ),
];

#[test]
fn actual_source_statement_shapes_are_rejected_by_the_ast_route()
-> Result<(), Box<dyn std::error::Error>> {
    let fixture = Fixture::copy_mermaid_classic_inputs(INPUTS)?;
    mermaid_classic_scripts::inspect_root(fixture.root())?;
    reject_mutations(
        &fixture,
        INPUTS[SCRIPT_SOURCE_INDEX],
        SCRIPT_STATEMENT_MUTATIONS,
    )?;
    reject_mutations(
        &fixture,
        INPUTS[SCRIPT_SOURCE_INDEX],
        SCRIPT_INCLUDE_MUTATIONS,
    )?;
    reject_mutations(
        &fixture,
        INPUTS[REALM_SOURCE_INDEX],
        REALM_STATEMENT_MUTATIONS,
    )?;
    Ok(())
}

#[test]
fn mermaid_script_producers_reject_invalid_ast_shapes() -> Result<(), Box<dyn std::error::Error>> {
    let fixture = Fixture::copy_mermaid_classic_inputs(INPUTS)?;
    reject_mutations(
        &fixture,
        INPUTS[0],
        &[
            (
                "uses_zenuml_runtime: bool,",
                "other: bool,",
                "mermaid-scripts:parameters",
            ),
            (
                "Self::build_scripts(\n            bundle,\n            MERMAID_ZENUML_RUNTIME,\n            request_json,\n            diagram_type == MermaidDiagramType::Zenuml,\n        )",
                "bundle",
                "mermaid-scripts:forward",
            ),
            (
                "format!(\"katanaRunMermaidRuntime({request_json});\")",
                "request_json",
                "mermaid-scripts:format",
            ),
        ],
    )
}

#[test]
fn mermaid_parser_pin_rejects_changed_workspace_manifest() -> Result<(), Box<dyn std::error::Error>>
{
    let fixture = Fixture::copy_mermaid_classic_inputs(INPUTS)?;
    let manifest = fixture.root().join("Cargo.toml");
    let mut text = std::fs::read_to_string(&manifest)?;
    text.push('\n');
    std::fs::write(manifest, text)?;
    assert_eq!(
        mermaid_classic_scripts::inspect_root(fixture.root())
            .err()
            .as_deref(),
        Some("parser-pin:build-input-drift")
    );
    Ok(())
}

#[test]
fn mermaid_inspection_rejects_missing_source() -> Result<(), Box<dyn std::error::Error>> {
    let fixture = Fixture::copy_mermaid_classic_inputs(INPUTS)?;
    std::fs::remove_file(fixture.root().join(INPUTS[0]))?;
    assert!(mermaid_classic_scripts::inspect_root(fixture.root()).is_err());
    Ok(())
}
