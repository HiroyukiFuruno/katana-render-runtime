import fs from "node:fs";
import path from "node:path";
import { sharedSvgCaptureUnusedContext } from "./runtime-unused-contexts";
import {
  BrowserUnusedOrigin,
  physicalUnusedSource,
  sharedSvgCaptureRoute,
} from "./runtime-unused-origin";
import { browserRoot } from "./unused-browser-fixture";
import { directory } from "./unused-source-fixture";

export const sizingRoot = fs.mkdtempSync(path.join(directory, "shared-svg-"));
for (const binding of sharedSvgCaptureRoute) {
  const target = path.join(sizingRoot, binding.sourcePath);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.copyFileSync(path.join(browserRoot, binding.sourcePath), target);
}
export const sizingRaw = new Map<string, ReturnType<typeof physicalUnusedSource>>();
export const sizingContext = sharedSvgCaptureUnusedContext(sizingRoot, sizingRaw);
const selectedsizingOrigin = sizingContext.origin;
if (!(selectedsizingOrigin instanceof BrowserUnusedOrigin))
  throw new Error("missing shared sizing origin");
export const sizingOrigin = selectedsizingOrigin;
const program = sizingOrigin.programs[0];
const helper = sizingRaw.get(sharedSvgCaptureRoute[2].sourcePath);
if (!program || !helper) throw new Error("missing actual shared sizing callback");
export const sizingProgram = program;
export const sizingHelper = helper;

export function liveSharedSvgRoute(
  raw: ReadonlyMap<string, ReturnType<typeof physicalUnusedSource>>,
) {
  return sharedSvgCaptureRoute.map(({ sourcePath }) => {
    const source = raw.get(sourcePath);
    if (!source) throw new Error(`missing shared SVG source: ${sourcePath}`);
    const sourceSha256 = physicalUnusedSource(Buffer.from(source.code)).sha256;
    if (source.sha256 !== sourceSha256)
      throw new Error(`changed shared SVG raw digest: ${sourcePath}`);
    return { sourcePath, sourceSha256 };
  });
}
