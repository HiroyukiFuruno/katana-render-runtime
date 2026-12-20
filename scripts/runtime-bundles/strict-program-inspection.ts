import { parseSync } from "@swc/core";
import { inspectOfficialUnusedCallbacks, rendererSource } from "./official-browser-callbacks";
import {
  type BrowserUnusedProgram,
  browserAstNodes,
  inspectSharedSvgCaptureProgram,
  physicalUnusedSource,
  type RawUnusedSource,
  sharedSvgCaptureRoute,
} from "./runtime-unused-origin";
import { strictSemanticSha256 } from "./strict-helper-inventory";
import { strictHelperCallbacks } from "./strict-page-calls";
import {
  officialStrictCallerMethods,
  officialStrictConsumerRoute,
  officialStrictProgramSchema,
  strictCaptureSource,
  strictImageSource,
} from "./strict-page-contract";

function verifyOfficialStrictCallers(raw: ReadonlyMap<string, RawUnusedSource>) {
  for (const [sourcePath, methods] of Object.entries(officialStrictCallerMethods)) {
    const source = raw.get(sourcePath);
    if (!source) throw new Error("missing official strict caller");
    const nodes = browserAstNodes(parseSync(source.code, { syntax: "typescript" }));
    for (const [method, sha256] of Object.entries(methods)) {
      const owners = nodes.filter(
        ({ node, method: name }) =>
          ["ClassMethod", "MethodProperty"].includes(String(node.type)) && name === method,
      );
      if (owners.length !== 1 || !owners[0] || strictSemanticSha256(owners[0].node) !== sha256)
        throw new Error(`official strict caller call/branch changed: ${sourcePath}:${method}`);
    }
  }
}

export function inspectOfficialStrictPrograms(
  raw: ReadonlyMap<string, RawUnusedSource>,
): BrowserUnusedProgram[] {
  inspectSharedSvgCaptureProgram(raw);
  const consumerRoute = officialStrictConsumerRoute.map((binding, index) => {
    const source = raw.get(binding.sourcePath);
    if (
      !source ||
      physicalUnusedSource(Buffer.from(source.code)).sha256 !== source.sha256 ||
      (index >= sharedSvgCaptureRoute.length && source.sha256 !== binding.sourceSha256)
    )
      throw new Error(`missing/stale official strict physical source: ${binding.sourcePath}`);
    return { sourcePath: binding.sourcePath, sourceSha256: source.sha256 };
  });
  const renderer = raw.get(rendererSource),
    capture = raw.get(strictCaptureSource),
    images = raw.get(strictImageSource);
  if (!renderer || !capture || !images)
    throw new Error("missing official strict callback producers");
  const vendor = inspectOfficialUnusedCallbacks(rendererSource, renderer.code).filter(
    (callback) => callback.method === "renderVendorOriginalSvg",
  );
  if (vendor.length !== 1 || !vendor[0]) throw new Error("unknown official strict vendor callback");
  const programs: BrowserUnusedProgram[] = [
    {
      ...vendor[0],
      sourcePath: rendererSource,
      sourceSha256: renderer.sha256,
      role: "callback",
      consumerRoute,
    },
    ...strictHelperCallbacks(strictCaptureSource, capture, consumerRoute),
    ...strictHelperCallbacks(strictImageSource, images, consumerRoute),
  ];
  verifyOfficialStrictCallers(raw);
  for (const binding of officialStrictConsumerRoute)
    if (!raw.has(binding.sourcePath))
      throw new Error(`official strict owned source pin changed: ${binding.sourcePath}`);
  if (programs.length !== 5) throw new Error("unknown official strict five callback schedule");
  return programs.map((program) => {
    const validated = officialStrictProgramSchema.parse(program);
    if (JSON.stringify(validated.consumerRoute) !== JSON.stringify(consumerRoute))
      throw new Error("official strict source route differs from live physical inputs");
    return validated;
  });
}
