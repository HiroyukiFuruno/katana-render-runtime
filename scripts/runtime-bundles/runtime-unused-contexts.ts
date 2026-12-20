import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { resolveOfficialRendererAssetInputs } from "../mermaid/official-renderer-asset-inputs";
import { assembleOfficialBrowserContext } from "./official-mermaid-context";
import { runtimeBundleDefinitions } from "./runtime-bundle-definitions";
import { RuntimeFragmentLoader } from "./runtime-fragment-loader";
import { readClassicUnusedBindings } from "./runtime-unused-classic-binding";
import { type UnusedClassicInputs, unusedClassicInputs } from "./runtime-unused-classic-capture";
import {
  BrowserUnusedOrigin,
  physicalUnusedSource,
  type RawUnusedSource,
  RuntimeUnusedOrigin,
} from "./runtime-unused-origin";
import { officialStrictConsumerRoute } from "./strict-page-contract";
import { inspectOfficialStrictPrograms } from "./strict-program-inspection";
import { browserLintProjection } from "./unused-browser-projection";
import { nativeWidthUnusedContext } from "./unused-native-width-context";
import { nodeFunctionUnusedContext, sharedSvgCaptureUnusedContext } from "./unused-node-contexts";
import {
  type OfficialStrictExternalInput,
  type RuntimeUnusedContext,
  readUnusedPhysicalSource,
  verifyUnusedSources,
} from "./unused-physical-source";

export function runtimeUnusedContexts(
  root: string,
  inputs = actualOfficialStrictInputs(),
  classicInputs: UnusedClassicInputs = unusedClassicInputs(inputs.argv),
) {
  const definitions = runtimeBundleDefinitions();
  const classic = definitions.filter((definition) => definition.bundledEntryPath === null);
  if (classic.map((definition) => definition.name).join("\0") !== "mermaid\0drawio\0zenuml")
    throw new Error("unknown classic registry");
  const raw = new Map<string, RawUnusedSource>();
  for (const definition of classic)
    for (const fragment of definition.fragments)
      if (!raw.has(fragment.sourcePath))
        raw.set(fragment.sourcePath, readUnusedPhysicalSource(root, fragment.sourcePath));
  const loader = new RuntimeFragmentLoader(root);
  const contexts: RuntimeUnusedContext[] = classic.map((definition) => {
    const provenance = loader.loadDefinitionWithProvenance(definition);
    const normal = loader.loadDefinition(definition);
    const codeBytesEqual = Buffer.from(normal).equals(Buffer.from(provenance.code));
    if (!codeBytesEqual) throw new Error("canonical code bytes changed");
    return {
      name: definition.name,
      stages: ["assembled", "normalized"],
      origin: new RuntimeUnusedOrigin(provenance, raw),
      codeBytesEqual,
    };
  });
  contexts.push(
    officialMermaidUnusedContext(root, raw),
    nativeWidthUnusedContext(root, raw),
    nodeFunctionUnusedContext(root, raw),
    sharedSvgCaptureUnusedContext(root, raw),
    officialStrictUnusedContext(root, raw, inputs),
  );
  verifyUnusedSources(root, raw);
  const module = definitions.find((definition) => definition.name === "mathjax");
  if (!module || module.bundledEntryPath === null)
    throw new Error("missing separate MathJax module");
  const classicCaptureBindings = readClassicUnusedBindings(classicInputs);
  return { contexts, raw, moduleEntry: module.bundledEntryPath, classicCaptureBindings };
}

export interface OfficialStrictInputOptions {
  readonly argv: readonly string[];
  readonly env: Readonly<Record<string, string | undefined>>;
  readonly cwd: string;
  readonly home: string;
}

export function actualOfficialStrictInputs(): OfficialStrictInputOptions {
  return { argv: process.argv.slice(2), env: process.env, cwd: process.cwd(), home: os.homedir() };
}

function officialStrictExternalInput(
  option: OfficialStrictExternalInput["option"],
  absolutePath: string,
): OfficialStrictExternalInput {
  if (!path.isAbsolute(absolutePath) || !fs.lstatSync(absolutePath).isFile())
    throw new Error(`official strict external input is not a regular file: ${absolutePath}`);
  const bytes = fs.readFileSync(absolutePath);
  const source = physicalUnusedSource(bytes);
  return Object.freeze({ option, absolutePath, sha256: source.sha256, byteLength: bytes.length });
}

export function verifyOfficialStrictExternalInputs(inputs: readonly OfficialStrictExternalInput[]) {
  if (inputs.map((input) => input.option).join("/") !== "mermaidJs/mermaidZenumlJs")
    throw new Error("unknown official strict external input inventory/order");
  for (const input of inputs) {
    const current = officialStrictExternalInput(input.option, input.absolutePath);
    if (current.sha256 !== input.sha256 || current.byteLength !== input.byteLength)
      throw new Error(`official strict external input changed: ${input.absolutePath}`);
  }
}

export function officialStrictUnusedContext(
  root: string,
  raw: Map<string, RawUnusedSource>,
  inputs: OfficialStrictInputOptions,
): RuntimeUnusedContext {
  for (const binding of officialStrictConsumerRoute) {
    const source = readUnusedPhysicalSource(root, binding.sourcePath),
      previous = raw.get(binding.sourcePath);
    if (previous && previous.sha256 !== source.sha256)
      throw new Error("changed official strict owned input");
    raw.set(binding.sourcePath, source);
  }
  const programs = inspectOfficialStrictPrograms(raw);
  const selected = resolveOfficialRendererAssetInputs(
    inputs.argv,
    inputs.env,
    inputs.cwd,
    inputs.home,
  );
  const externalInputs = Object.freeze([
    officialStrictExternalInput("mermaidJs", selected.mermaidJs),
    officialStrictExternalInput("mermaidZenumlJs", selected.mermaidZenumlJs),
  ]);
  verifyOfficialStrictExternalInputs(externalInputs);
  const { code, map } = browserLintProjection(programs, raw);
  return {
    name: "official-mermaid-strict-browser",
    stages: ["assembled"],
    programs,
    externalInputs,
    codeBytesEqual: false,
    origin: new BrowserUnusedOrigin(code, map, programs, raw),
  };
}

export {
  inspectOfficialUnusedCallbacks,
  type OfficialUnusedCallback,
} from "./official-browser-callbacks";
export function officialMermaidUnusedContext(
  root: string,
  raw: Map<string, RawUnusedSource>,
): RuntimeUnusedContext {
  if (fs.realpathSync(process.cwd()) !== root) throw new Error("browser provider root mismatch");
  return assembleOfficialBrowserContext(root, raw);
}
export { inspectNodeFunctionPrograms } from "./runtime-unused-origin";
export { officialStrictConsumerRoute, officialStrictProgramSchema } from "./strict-page-contract";
export { inspectOfficialStrictPrograms } from "./strict-program-inspection";
export { nativeWidthUnusedContext } from "./unused-native-width-context";
export { inspectNativeWidthResultLiteral } from "./unused-native-width-route";
export {
  nodeFunctionUnusedContext,
  sequenceVmUnusedContext,
  sharedSvgCaptureUnusedContext,
} from "./unused-node-contexts";
export {
  incompleteUnusedConsumers,
  type OfficialStrictExternalInput,
  type RuntimeUnusedContext,
  readUnusedPhysicalSource,
  verifyUnusedSources,
} from "./unused-physical-source";
