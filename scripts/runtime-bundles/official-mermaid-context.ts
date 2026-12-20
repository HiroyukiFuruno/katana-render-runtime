import path from "node:path";
import { MermaidRuntimeScripts } from "../mermaid/official-renderer-i18n";
import {
  determinismSource,
  inspectOfficialUnusedCallbacks,
  rendererSource,
} from "./official-browser-callbacks";
import {
  OFFICIAL_BROWSER_CONSUMER_PINS,
  OFFICIAL_BROWSER_PROVIDER_COUNT,
} from "./official-browser-consumer-contract";
import {
  BrowserUnusedOrigin,
  type BrowserUnusedProgram,
  type RawUnusedSource,
} from "./runtime-unused-origin";
import { browserLintProjection } from "./unused-browser-projection";
import { type RuntimeUnusedContext, readUnusedPhysicalSource } from "./unused-physical-source";

export function assembleOfficialBrowserContext(
  root: string,
  raw: Map<string, RawUnusedSource>,
): RuntimeUnusedContext {
  // 正規consumerの既存レビュー済み経路を再利用する。経路変更時はprovider/modeを再レビューする。
  for (const [name, sha256] of Object.entries(OFFICIAL_BROWSER_CONSUMER_PINS)) {
    const source = readUnusedPhysicalSource(root, name);
    if (source.sha256 !== sha256) throw new Error("changed official browser consumer route");
    raw.set(name, source);
  }
  const provider = [...MermaidRuntimeScripts.paths(), MermaidRuntimeScripts.zenumlBridgePath()];
  if (
    provider.length !== OFFICIAL_BROWSER_PROVIDER_COUNT ||
    new Set(provider).size !== OFFICIAL_BROWSER_PROVIDER_COUNT
  )
    throw new Error("unknown browser provider inventory");
  const programs: BrowserUnusedProgram[] = provider.flatMap((file) => {
    const sourcePath = path.relative(root, file).split(path.sep).join("/");
    const source = readUnusedPhysicalSource(root, sourcePath);
    const previous = raw.get(sourcePath);
    if (previous && previous.sha256 !== source.sha256)
      throw new Error("changed browser provider input");
    raw.set(sourcePath, source);
    if (source.code.length === 0) return [];
    return [
      {
        sourcePath,
        sourceSha256: source.sha256,
        role: "provider",
        mode: "owned-reference",
        start: 0,
        end: source.code.length,
        removals: [],
        data: null,
      },
    ];
  });
  for (const sourcePath of [determinismSource, rendererSource]) {
    const source = readUnusedPhysicalSource(root, sourcePath);
    raw.set(sourcePath, source);
    for (const callback of inspectOfficialUnusedCallbacks(sourcePath, source.code))
      programs.push({ ...callback, sourcePath, sourceSha256: source.sha256, role: "callback" });
  }
  const selected = programs.filter((program) => program.mode !== "strictVendorOriginal");
  const { code, map } = browserLintProjection(selected, raw);
  return {
    name: "official-mermaid-browser",
    stages: ["assembled"],
    programs,
    codeBytesEqual: false,
    origin: new BrowserUnusedOrigin(code, map, selected, raw),
  };
}
