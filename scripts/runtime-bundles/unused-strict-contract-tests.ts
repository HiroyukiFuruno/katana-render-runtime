import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { unusedProgramMetadata } from "./runtime-unused-check";
import {
  inspectOfficialStrictPrograms,
  officialStrictConsumerRoute,
  officialStrictUnusedContext,
  verifyOfficialStrictExternalInputs,
} from "./runtime-unused-contexts";
import {
  BrowserUnusedOrigin,
  physicalUnusedSource,
  sharedSvgCaptureRoute,
} from "./runtime-unused-origin";
import { diagnosticAt } from "./unused-source-fixture";
import { strictBoundaryMutations } from "./unused-strict-boundaries";
import { strictPhysicalFixture } from "./unused-strict-fixture";

export function unusedStrictContractTests(): void {
  test.each(strictBoundaryMutations)(
    "official strict producer rejects $kind before admitting closure",
    ({ pathIndex, change, error }) => {
      const { raw } = strictPhysicalFixture();
      expect(inspectOfficialStrictPrograms(raw)).toHaveLength(5);
      const binding = officialStrictConsumerRoute[pathIndex],
        source = raw.get(binding.sourcePath);
      if (!source) throw new Error("missing mutation source");
      const changed = change(source.code);
      expect(changed).not.toBe(source.code);
      const mutated = new Map(raw);
      mutated.set(binding.sourcePath, physicalUnusedSource(Buffer.from(changed)));
      expect(() => inspectOfficialStrictPrograms(mutated)).toThrow(
        new RegExp(
          `${error}|changed/missing shared SVG consumer|missing/stale official strict physical source`,
        ),
      );
    },
  );

  test.each(officialStrictConsumerRoute)(
    "official strict physical fixture rejects missing/stale $sourcePath",
    (binding) => {
      const { root, raw, inputs } = strictPhysicalFixture();
      expect(inspectOfficialStrictPrograms(raw)).toHaveLength(5);
      const missing = new Map(raw);
      missing.delete(binding.sourcePath);
      expect(() => inspectOfficialStrictPrograms(missing)).toThrow(
        sharedSvgCaptureRoute.some(({ sourcePath }) => sourcePath === binding.sourcePath)
          ? "changed/missing shared SVG consumer"
          : "missing/stale official strict physical source",
      );
      const source = raw.get(binding.sourcePath);
      if (!source) throw new Error("missing stale fixture source");
      const stale = new Map(raw);
      stale.set(binding.sourcePath, { ...source, sha256: "0".repeat(64) });
      expect(() => inspectOfficialStrictPrograms(stale)).toThrow(
        sharedSvgCaptureRoute.some(({ sourcePath }) => sourcePath === binding.sourcePath)
          ? "changed/missing shared SVG consumer"
          : "missing/stale official strict physical source",
      );
      fs.appendFileSync(path.join(root, binding.sourcePath), "\n// physical drift\n");
      expect(() => officialStrictUnusedContext(root, raw, inputs)).toThrow(
        "changed official strict owned input",
      );
    },
  );

  test("official strict callback mappings preserve exact physical identifiers and reject map position tampering", () => {
    const { context, raw } = strictPhysicalFixture();
    if (!(context.origin instanceof BrowserUnusedOrigin) || !context.programs)
      throw new Error("missing strict mapped context");
    for (const marker of ["mermaid", "expectedDocument", "capture", "namespace", "loadAndDecode"]) {
      const generated = context.origin.assembled.indexOf(`const ${marker}`) + 6;
      const origin = context.origin.resolve(
        diagnosticAt(context.origin.assembled, generated, marker.length),
        "assembled",
      );
      expect(raw.get(origin.sourcePath)?.code.slice(origin.start, origin.end)).toBe(marker);
    }
    const strictOrigin = context.origin,
      strictPrograms = context.programs;
    const program = strictPrograms[0];
    if (!program) throw new Error("missing strict first program");
    expect(
      () =>
        new BrowserUnusedOrigin(
          strictOrigin.assembled,
          strictOrigin.map,
          [{ ...program, start: program.start + 1 }, ...strictPrograms.slice(1)],
          raw,
        ),
    ).toThrow("changed browser projection/program order");
  });

  test.each([
    "runtimeAstSha256",
    "callAstSha256",
    "consumerRoute",
    "start",
    "end",
    "role",
    "mode",
  ] as const)("official strict metadata schema rejects changed %s", (field) => {
    const { context } = strictPhysicalFixture();
    const programs = context.programs;
    if (!programs || !context.externalInputs) throw new Error("missing strict schema fixture");
    expect(() =>
      unusedProgramMetadata(context.name, programs, context.externalInputs),
    ).not.toThrow();
    const changed: Record<string, unknown> = { ...programs[0] };
    if (field === "consumerRoute") changed[field] = [];
    else if (field === "start") changed[field] = -1;
    else if (field === "end") changed[field] = true;
    else delete changed[field];
    expect(() =>
      unusedProgramMetadata(
        context.name,
        [changed as unknown as (typeof programs)[number], ...programs.slice(1)],
        context.externalInputs,
      ),
    ).toThrow();
  });

  test("official strict pre-projection snapshot rejects same-length asset mutation", () => {
    const { context, zenuml } = strictPhysicalFixture();
    if (!context.externalInputs) throw new Error("missing pre-projection snapshot");
    const externalInputs = context.externalInputs;
    expect(() => verifyOfficialStrictExternalInputs(externalInputs)).not.toThrow();
    const previous = fs.readFileSync(zenuml);
    const changed = Buffer.from(previous);
    changed[0] = changed[0] === 119 ? 118 : 119;
    fs.writeFileSync(zenuml, changed);
    expect(changed.length).toBe(previous.length);
    expect(() => verifyOfficialStrictExternalInputs(externalInputs)).toThrow(
      "official strict external input changed",
    );
  });

  test.each([1, 3])("official strict metadata rejects same-module callback swap at %s", (index) => {
    const { context } = strictPhysicalFixture();
    const programs = context.programs;
    if (!programs) throw new Error("missing strict order fixture");
    const changed = [...programs];
    const first = changed[index],
      second = changed[index + 1];
    if (!first || !second) throw new Error("missing strict adjacent callbacks");
    changed[index] = second;
    changed[index + 1] = first;
    expect(() => unusedProgramMetadata(context.name, changed, context.externalInputs)).toThrow(
      "callback manifest order",
    );
  });
}
