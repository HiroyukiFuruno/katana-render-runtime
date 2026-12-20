import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { NATIVE_WIDTH_CONSUMER_PINS } from "./native-width-consumer-contract";
import { preSplitFactRoot } from "./pre-split-facts";
import { inspectNativeWidthConsumerFacts } from "./runtime-unused-native-width-hash";
import {
  BrowserUnusedOrigin,
  type BrowserUnusedProgram,
  type RawUnusedSource,
} from "./runtime-unused-origin";
import { browserLintProjection } from "./unused-browser-projection";
import {
  inspectNativeWidthResultLiteral,
  inspectNativeWidthV8Route,
  nativeWidthBBoxTrace,
  nativeWidthDiagramRuntime,
  nativeWidthHelper,
  nativeWidthLibrary,
  nativeWidthRoute,
  nativeWidthTrace,
  nativeWidthV8Script,
  nativeWidthV8ScriptSha256,
} from "./unused-native-width-route";
import { type RuntimeUnusedContext, readUnusedPhysicalSource } from "./unused-physical-source";

export function nativeWidthUnusedContext(
  root: string,
  raw: Map<string, RawUnusedSource>,
): RuntimeUnusedContext {
  // 変異確認用に渡された作業領域は置き換えない。
  if (root !== fs.realpathSync(path.resolve(import.meta.dir, "../..")))
    return physicalWidthContext(root, raw);
  const fixture = preSplitFactRoot(os.tmpdir(), nativeWidthRoute);
  try {
    return physicalWidthContext(fixture, raw);
  } finally {
    fs.rmSync(fixture, { recursive: true, force: true });
  }
}

function physicalWidthContext(
  root: string,
  raw: Map<string, RawUnusedSource>,
): RuntimeUnusedContext {
  const sources = new Map<string, RawUnusedSource>();
  for (const sourcePath of nativeWidthRoute) {
    const source = readUnusedPhysicalSource(root, sourcePath);
    const expected =
      NATIVE_WIDTH_CONSUMER_PINS[sourcePath as keyof typeof NATIVE_WIDTH_CONSUMER_PINS];
    if (expected && source.sha256 !== expected)
      throw new Error(`changed native width consumer: ${sourcePath}`);
    if (sourcePath === nativeWidthV8Script && source.sha256 !== nativeWidthV8ScriptSha256)
      throw new Error(`changed native width consumer: ${sourcePath}`);
    const previous = raw.get(sourcePath);
    if (previous && previous.sha256 !== source.sha256)
      throw new Error("changed native width input");
    raw.set(sourcePath, source);
    sources.set(sourcePath, source);
  }
  const diagram = sources.get(nativeWidthDiagramRuntime);
  const library = sources.get(nativeWidthLibrary);
  const v8Script = sources.get(nativeWidthV8Script);
  if (!diagram || !library || !v8Script) throw new Error("missing native width physical input");
  try {
    inspectNativeWidthConsumerFacts(root, sources);
  } catch (error) {
    throw new Error(`changed native width consumer: ${String(error)}`);
  }
  inspectNativeWidthV8Route(diagram.code, library.code, v8Script.code);
  const route = nativeWidthRoute.map((sourcePath) => {
    const source = sources.get(sourcePath);
    if (!source) throw new Error("missing native width physical input");
    return { sourcePath, sourceSha256: source.sha256 };
  });
  const helper = raw.get(nativeWidthHelper),
    trace = raw.get(nativeWidthTrace),
    bboxTrace = raw.get(nativeWidthBBoxTrace);
  if (!helper || !trace || !bboxTrace) throw new Error("missing native width physical input");
  const programs: BrowserUnusedProgram[] = [
    {
      sourcePath: nativeWidthTrace,
      sourceSha256: trace.sha256,
      role: "native-test-trace",
      start: 0,
      end: trace.code.length,
      mode: "rust-native-test",
      removals: [],
      data: null,
      consumerRoute: route,
    },
    {
      sourcePath: nativeWidthBBoxTrace,
      sourceSha256: bboxTrace.sha256,
      role: "native-test-trace",
      start: 0,
      end: bboxTrace.code.length,
      mode: "rust-native-test",
      removals: [],
      data: null,
      consumerRoute: route,
    },
    {
      sourcePath: nativeWidthHelper,
      sourceSha256: helper.sha256,
      role: "rust-result-literal",
      ...inspectNativeWidthResultLiteral(nativeWidthHelper, helper.code),
      mode: "rust-native-test",
      removals: [],
      data: null,
      consumerRoute: route,
    },
  ];
  const { code, map } = browserLintProjection(programs, raw, "rust-native-width");
  return {
    name: "rust-native-width-test-result",
    stages: ["assembled"],
    programs,
    codeBytesEqual: false,
    origin: new BrowserUnusedOrigin(code, map, programs, raw, "rust-native-width"),
  };
}
