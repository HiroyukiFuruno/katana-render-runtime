import { createHash } from "node:crypto";
import { parseSync } from "@swc/core";
import { NATIVE_WIDTH_CONSUMER_PINS } from "./native-width-consumer-contract";
import { NATIVE_WIDTH_HASH_INPUT_PATHS } from "./runtime-unused-native-width-hash";
import { RUST_CLASSIC_INPUT_PATHS } from "./runtime-unused-rust-classic";

const nativeWidthBase = "crates/katana-render-runtime/src/markdown/mermaid_renderer/";
export const nativeWidthHelper = `${nativeWidthBase}js_runtime_native_width_helpers.rs`;
export const nativeWidthTrace = `${nativeWidthBase}js_runtime_native_width_trace.js`;
export const nativeWidthBBoxTrace = `${nativeWidthBase}js_runtime_native_width_bbox_trace.js`;
export const nativeWidthV8Script = "crates/katana-render-runtime/src/v8_script.rs";
export const nativeWidthLibrary = "crates/katana-render-runtime/src/lib.rs";
export const nativeWidthDiagramRuntime =
  "crates/katana-render-runtime/src/markdown/diagram_js_runtime.rs";
const nativeWidthDiagramProjectionSha256 =
  "7c8f590e31555dba41d4536163fce4a68cf73cd5686ecd79ae2a917451811752";
export const nativeWidthV8ScriptSha256 =
  "b315e536cd2bb168380d032f6bea1298f58c6b7197608e087536fa0feded1a8f";
const nativeWidthV8Import = "use crate::v8_script::ScriptCompiler;";
const nativeWidthV8CompileCall = "v8::Script::compile(scope, source, Some(&origin))";
const nativeWidthV8CompilerCall = "ScriptCompiler::compile_with_origin(scope, source, origin_name)";
export const nativeWidthRoute = [
  ...new Set([
    ...Object.keys(NATIVE_WIDTH_CONSUMER_PINS),
    ...NATIVE_WIDTH_HASH_INPUT_PATHS,
    nativeWidthDiagramRuntime,
    nativeWidthLibrary,
    nativeWidthV8Script,
    ...RUST_CLASSIC_INPUT_PATHS,
  ]),
];

function exactSingle(source: string, value: string, label: string) {
  const first = source.indexOf(value);
  if (first < 0 || source.indexOf(value, first + value.length) >= 0)
    throw new Error(`changed native width consumer: ${label}`);
  return first;
}

export function inspectNativeWidthV8Route(
  diagramSource: string,
  librarySource: string,
  v8ScriptSource: string,
) {
  const renderStart = exactSingle(
    diagramSource,
    "    pub(crate) fn render(",
    nativeWidthDiagramRuntime,
  );
  const ensureStart = exactSingle(
    diagramSource,
    "    pub(crate) fn ensure_initialized(",
    nativeWidthDiagramRuntime,
  );
  const evaluateStart = exactSingle(diagramSource, "fn evaluate(", nativeWidthDiagramRuntime);
  const resolveStart = exactSingle(diagramSource, "fn resolve_value(", nativeWidthDiagramRuntime);
  if (ensureStart <= renderStart || resolveStart <= evaluateStart)
    throw new Error(`changed native width consumer: ${nativeWidthDiagramRuntime}`);
  const projection =
    diagramSource.slice(renderStart, ensureStart) +
    diagramSource.slice(evaluateStart, resolveStart);
  exactSingle(diagramSource, nativeWidthV8CompilerCall, nativeWidthDiagramRuntime);
  if (
    createHash("sha256").update(projection).digest("hex") !== nativeWidthDiagramProjectionSha256 ||
    diagramSource.includes("v8::ScriptOrigin::new(") ||
    diagramSource.includes("v8::Script::compile(")
  )
    throw new Error(`changed native width consumer: ${nativeWidthDiagramRuntime}`);

  if (librarySource.match(/^mod v8_script;$/gmu)?.length !== 1)
    throw new Error(`changed native width consumer: ${nativeWidthLibrary}`);
  exactSingle(diagramSource, nativeWidthV8Import, nativeWidthDiagramRuntime);
  exactSingle(v8ScriptSource, nativeWidthV8CompileCall, nativeWidthV8Script);
  exactSingle(v8ScriptSource, "v8::ScriptOrigin::new(", nativeWidthV8Script);
}
// 実test登録→trace挿入→result追加→単一V8Contextの順をレビュー済み経路に限定する。
// 経路変更時はsource-mapの成功だけで実consumerを認定せず再レビューする。
export function inspectNativeWidthResultLiteral(sourcePath: string, code: string) {
  if (sourcePath !== nativeWidthHelper) throw new Error("unknown native width result producer");
  // Rustの一般構文を推論せず、実無escape literalだけを物理範囲へ対応させる。
  const prefix = "fn result_script() -> &'static str {\n    \"";
  const start = code.indexOf(prefix) + prefix.length;
  if (start < prefix.length || code.indexOf(prefix, start) !== -1)
    throw new Error("missing/unknown native width result literal");
  const end = code.indexOf('"\n}', start);
  const literal = code.slice(start, end);
  if (
    end < start ||
    /["\\\r\n]/u.test(literal) ||
    literal !==
      "if (globalThis.__krrActualBBoxTraceOverflow) throw new Error('native width getBBox trace overflow'); if (globalThis.__krrActualBBoxTraceFailure) throw new Error('native width getBBox snapshot failed: ' + globalThis.__krrActualBBoxTraceFailure); JSON.stringify({ calls: globalThis.__krrActualWidths, boxes: globalThis.__krrActualBBoxes, c4DescriptionRows: globalThis.__krrC4DescriptionRows, svg: globalThis.__krrRenderedSvg, probes: nativeWidthProbeResult() })"
  )
    throw new Error("unknown native width result literal shape");
  parseSync(literal, { syntax: "ecmascript" });
  return { start, end };
}
