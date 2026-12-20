import { nativeBase } from "./unused-width-fixture";

export const nativeRouteMutations = new Map<string, (source: string) => string>([
  [
    "crates/katana-render-runtime/src/markdown/mermaid_renderer/mod.rs",
    (source) => source.replace("source: &str", "source: &String"),
  ],
  [
    `${nativeBase}js_runtime.rs`,
    (source) => source.replace('"mermaid-svg-id-v1"', '"changed-mermaid-svg-id"'),
  ],
  [
    `${nativeBase}render.rs`,
    (source) =>
      source.replace(
        "MERMAID_RENDER_CACHE_SCHEMA.hash(&mut hasher);",
        "CHANGED_RENDER_CACHE_SCHEMA.hash(&mut hasher);",
      ),
  ],
  [
    "crates/katana-render-runtime/src/markdown/diagram_js_runtime.rs",
    (source) =>
      source.replace(
        "rendered = evaluate(scope, script)?;",
        "let separate_context = v8::Context::new(scope, Default::default()); let mut separate_scope = v8::ContextScope::new(scope, separate_context); rendered = evaluate(&mut separate_scope, script)?;",
      ),
  ],
  [
    `${nativeBase}js_runtime_native_width_helpers.rs`,
    (source) => source.replace("scripts.push", "other_scripts.push"),
  ],
  [
    "crates/katana-render-runtime/src/lib.rs",
    (source) => source.replace("mod v8_script;", "pub mod v8_script;"),
  ],
  [
    "crates/katana-render-runtime/src/v8_script.rs",
    (source) =>
      source.replace(
        "v8::Script::compile(scope, source, Some(&origin))",
        "v8::Script::compile(scope, source, None)",
      ),
  ],
]);

export const nativeDiagramRouteMutations = new Map<string, (source: string) => string>([
  [
    "trace target",
    (source) =>
      source.replace(
        "katana_render_runtime::mermaid_classic_capture",
        "changed::mermaid_classic_capture",
      ),
  ],
  ["trace phase", (source) => source.replace('phase = "script"', 'phase = "changed"')],
  ["source", (source) => source.replace("code = script_code", "code = script.name")],
  ["name", (source) => source.replace("name = script.name", "name = script_code")],
  [
    "compile target",
    (source) =>
      source.replace(
        "compile_with_origin(scope, source, origin_name)",
        "compile_with_origin(scope, source, source)",
      ),
  ],
  [
    "complete before resolve",
    (source) =>
      source.replace(
        '    let resolved = resolve_value(scope, value)?;\n    tracing::event!(\n        target: "katana_render_runtime::mermaid_classic_capture",\n        tracing::Level::TRACE,\n        phase = "complete",\n    );',
        '    tracing::event!(\n        target: "katana_render_runtime::mermaid_classic_capture",\n        tracing::Level::TRACE,\n        phase = "complete",\n    );\n    let resolved = resolve_value(scope, value)?;',
      ),
  ],
  [
    "skip resolve",
    (source) =>
      source.replace(
        "let resolved = resolve_value(scope, value)?;",
        "let resolved = value.to_rust_string_lossy(scope);",
      ),
  ],
]);
