import { beforeAll } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { preSplitFactBytes } from "./pre-split-facts";
import { nativeWidthUnusedContext } from "./runtime-unused-contexts";
import { NATIVE_WIDTH_HASH_INPUT_PATHS } from "./runtime-unused-native-width-hash";
import { BrowserUnusedOrigin, physicalUnusedSource } from "./runtime-unused-origin";
import { RUST_CLASSIC_INPUT_PATHS } from "./runtime-unused-rust-classic";
import { directory, EXTERNAL_FACTS_SETUP_TIMEOUT_MS } from "./unused-source-fixture";

export const nativeBase = "crates/katana-render-runtime/src/markdown/mermaid_renderer/";
export const nativeHelper = `${nativeBase}js_runtime_native_width_helpers.rs`;
export const nativeTrace = `${nativeBase}js_runtime_native_width_trace.js`;
const nativeBBoxTrace = `${nativeBase}js_runtime_native_width_bbox_trace.js`;
export const nativeScripts = `${nativeBase}js_runtime_scripts.rs`;
export const nativeScriptTests = `${nativeBase}js_runtime_scripts_tests.rs`;
export const nativeRawIdentityRoute = new Set([
  "crates/katana-render-runtime/src/markdown/runtime_resource_loader.rs",
  "crates/katana-render-runtime/src/renderer/backends/mermaid.rs",
  "crates/katana-render-runtime/src/markdown/mermaid_renderer/render_instance.rs",
  "crates/katana-render-runtime/src/resource_bytes.rs",
]);
export const nativeRoute = [
  nativeHelper,
  `${nativeBase}js_runtime.rs`,
  `${nativeBase}js_runtime_native_width_tests.rs`,
  `${nativeBase}js_runtime_native_width_c4_description_tests.rs`,
  `${nativeBase}js_runtime_native_width_c4_tests.rs`,
  `${nativeBase}js_runtime_native_width_ishikawa_tests.rs`,
  `${nativeBase}js_runtime_native_width_oracle_boundary_tests.rs`,
  nativeTrace,
  nativeBBoxTrace,
  ...NATIVE_WIDTH_HASH_INPUT_PATHS,
  "crates/katana-render-runtime/src/markdown/diagram_js_runtime.rs",
  "crates/katana-render-runtime/src/lib.rs",
  "crates/katana-render-runtime/src/v8_script.rs",
  ...RUST_CLASSIC_INPUT_PATHS,
].filter((sourcePath, index, route) => route.indexOf(sourcePath) === index);
interface NativeWidthSources {
  nativeRoot: string;
  nativeRaw: Map<string, ReturnType<typeof physicalUnusedSource>>;
}

interface NativeWidthFixture extends NativeWidthSources {
  nativeContext: ReturnType<typeof nativeWidthUnusedContext>;
  nativeOrigin: BrowserUnusedOrigin;
}

let nativeWidthSourcesValue: NativeWidthSources | undefined;
export function nativeWidthSources(): NativeWidthSources {
  if (nativeWidthSourcesValue !== undefined) return nativeWidthSourcesValue;
  const nativeRoot = fs.mkdtempSync(path.join(directory, "native-width-"));
  const nativeRaw = new Map<string, ReturnType<typeof physicalUnusedSource>>();
  for (const name of new Set([...nativeRoute, ...RUST_CLASSIC_INPUT_PATHS])) {
    const target = path.join(nativeRoot, name);
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, preSplitFactBytes(name), { flag: "wx" });
    if (nativeRoute.includes(name))
      nativeRaw.set(name, physicalUnusedSource(fs.readFileSync(target)));
  }
  nativeWidthSourcesValue = { nativeRoot, nativeRaw };
  return nativeWidthSourcesValue;
}

let nativeWidthFixtureValue: NativeWidthFixture | undefined;
let nativeWidthFixtureFailure: unknown;
export function registerNativeFixture() {
  beforeAll(
    () => {
      try {
        nativeWidthFixture();
      } catch (error) {
        nativeWidthFixtureFailure = error;
      }
    },
    { timeout: EXTERNAL_FACTS_SETUP_TIMEOUT_MS },
  );
}
export function nativeWidthFixture(): NativeWidthFixture {
  if (nativeWidthFixtureFailure !== undefined) throw nativeWidthFixtureFailure;
  if (nativeWidthFixtureValue !== undefined) return nativeWidthFixtureValue;
  const sources = nativeWidthSources();
  const { nativeRoot, nativeRaw } = sources;
  const nativeContext = nativeWidthUnusedContext(nativeRoot, nativeRaw);
  const nativeOrigin = nativeContext.origin;
  if (!(nativeOrigin instanceof BrowserUnusedOrigin))
    throw new Error("missing native width origin");
  nativeWidthFixtureValue = { ...sources, nativeContext, nativeOrigin };
  return nativeWidthFixtureValue;
}
