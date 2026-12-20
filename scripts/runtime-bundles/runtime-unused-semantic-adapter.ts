import { execFileSync } from "node:child_process";
import { parseSync } from "@swc/core";
import { inspectUnusedBiomeReport } from "./runtime-unused-biome";
import { type RuntimeUnusedContext, readUnusedPhysicalSource } from "./runtime-unused-contexts";
import { entrypointReads, readEntrypointOwner } from "./runtime-unused-entrypoint-owner";
import {
  BrowserUnusedOrigin,
  browserAstNodes,
  inspectSequenceVmOwner,
} from "./runtime-unused-origin";
import { executeSemanticGroup } from "./semantic-execution";
import {
  type SemanticGroup,
  type SharedUnusedSemanticManifest,
  semanticContextPin,
  sharedUnusedSemanticManifestSchema,
} from "./semantic-manifest";
import { admitSemanticDirectory, currentSemanticContexts } from "./semantic-physical";
import { rawDiagnosticPoint, verifyPoint } from "./semantic-points";

export {
  type SharedUnusedSemanticManifest,
  semanticContextPin,
  sharedUnusedSemanticManifestSchema,
} from "./semantic-manifest";
export { sharedUnusedSemanticPoint } from "./semantic-points";

function registerGroupTarget(
  context: RuntimeUnusedContext,
  binding: SharedUnusedSemanticManifest["candidates"][number]["bindings"][number],
  symbol: string,
  category: string,
  group: SemanticGroup,
) {
  for (const selected of [binding.declaration, ...binding.reads])
    verifyPoint(context, binding.stage, selected, symbol, category, group);
  for (const selected of binding.reads) {
    if (selected.kind !== "generated-entrypoint") continue;
    if (group.owner && JSON.stringify(group.owner) !== JSON.stringify(selected.owner))
      throw new Error("mixed generated owner epochs");
    group.owner = selected.owner;
  }
  const result = { realm: binding.realm, stage: binding.stage, readCount: 0 };
  group.targets.push({ symbol, reads: binding.reads, declaration: binding.declaration, result });
  return result;
}

function verifyGroupOwnerSources(root: string, groups: Iterable<SemanticGroup>) {
  for (const group of groups)
    if (group.owner && JSON.stringify(readEntrypointOwner(root)) !== JSON.stringify(group.owner))
      throw new Error("owned entrypoint source changed during inspection");
}

export function inspectSharedUnusedSemantics(
  root: string,
  directory: string,
  inputContexts: readonly RuntimeUnusedContext[],
  report: unknown,
  exitCode: number,
  value: unknown,
) {
  const manifest = sharedUnusedSemanticManifestSchema.parse(value);
  const diagnostics = inspectUnusedBiomeReport(report, exitCode);
  admitSemanticDirectory(root, directory);
  const contexts = currentSemanticContexts(root, inputContexts);
  const inventory = new Map(
    contexts.flatMap((context) =>
      [...context.origin.raw].map(([sourcePath, source]) => [sourcePath, source.sha256] as const),
    ),
  );
  if (
    manifest.sources.length !== inventory.size ||
    new Set(manifest.sources.map((source) => source.sourcePath)).size !== inventory.size ||
    manifest.sources.some(
      (source) =>
        inventory.get(source.sourcePath) !== source.sourceSha256 ||
        readUnusedPhysicalSource(root, source.sourcePath).sha256 !== source.sourceSha256,
    )
  )
    throw new Error("changed semantic source inventory/pin");
  const pins = contexts.flatMap((context) =>
    context.stages.map((stage) => semanticContextPin(context, stage)),
  );
  if (JSON.stringify(pins) !== JSON.stringify(manifest.contexts))
    throw new Error("changed semantic realm/map inventory");
  if (
    manifest.candidates.length !== diagnostics.length ||
    new Set(manifest.candidates.map((candidate) => candidate.diagnosticIndex)).size !==
      diagnostics.length
  )
    throw new Error("unregistered raw diagnostic");
  const nodeVersion = execFileSync("node", ["--version"], {
    encoding: "utf8",
    timeout: 30000,
  }).trim();
  const groups = new Map<string, SemanticGroup>();
  const dispositions = manifest.candidates.map((candidate) => {
    const diagnostic = diagnostics[candidate.diagnosticIndex];
    if (
      diagnostic?.category !== "lint/correctness/noUnusedVariables" ||
      JSON.stringify(rawDiagnosticPoint(root, diagnostic)) !== JSON.stringify(candidate.raw)
    )
      throw new Error("changed raw diagnostic category/path/SHA/span");
    const bindingKeys = candidate.bindings.map((binding) => `${binding.realm}/${binding.stage}`);
    if (new Set(bindingKeys).size !== bindingKeys.length)
      throw new Error("duplicate semantic realm binding");
    const bound = candidate.bindings.map((binding) => {
      const context = contexts.find(
        (item) => item.name === binding.realm && item.stages.includes(binding.stage),
      );
      if (!context) throw new Error("missing/different semantic realm");
      const {
        kind: _kind,
        occurrence: _rawOccurrence,
        generatedStart: _start,
        generatedEnd: _end,
        ...raw
      } = binding.declaration;
      if (JSON.stringify(raw) !== JSON.stringify(candidate.raw))
        throw new Error("declaration/diagnostic mismatch");
      const code =
        binding.stage === "assembled" ? context.origin.assembled : context.origin.provenance.code;
      const key = `${binding.realm}/${binding.stage}`;
      const group = groups.get(key) ?? {
        code,
        nodes: browserAstNodes(parseSync(code, { syntax: "ecmascript" })),
        readEntrypoint: entrypointReads(root, context, binding.stage),
        owner: null,
        vmOwner:
          context.origin instanceof BrowserUnusedOrigin &&
          context.origin.projectionLabel === "sequence-vm-test"
            ? inspectSequenceVmOwner(context.origin.raw)
            : null,
        targets: [],
      };
      groups.set(key, group);
      return registerGroupTarget(context, binding, candidate.symbol, diagnostic.category, group);
    });
    return {
      diagnosticIndex: candidate.diagnosticIndex,
      symbol: candidate.symbol,
      provenLive: false,
      deadProved: false as const,
      bindings: bound,
    };
  });
  for (const [index, group] of [...groups.values()].entries())
    executeSemanticGroup(root, directory, index, group, nodeVersion);
  for (const disposition of dispositions)
    disposition.provenLive = disposition.bindings.some((binding) => binding.readCount > 0);
  for (const source of manifest.sources)
    if (readUnusedPhysicalSource(root, source.sourcePath).sha256 !== source.sourceSha256)
      throw new Error("semantic source changed during inspection");
  verifyGroupOwnerSources(root, groups.values());
  return {
    dispositions,
    semanticProcessCount: groups.size,
    scopeComplete: false as const,
    accepted: false as const,
    actualNative: false as const,
    actualBrowser: false as const,
    nodeVersion,
    typescriptVersion: manifest.typescriptVersion,
  };
}
