import { expect, test } from "bun:test";
import type { MathJaxModuleInspectionInput } from "./runtime-unused-mathjax";
import {
  canonicalMathJaxInspector,
  mathJaxInspectionCopy,
  secondMathJaxModule,
} from "./unused-mathjax-fixture";

export function unusedMathjaxMapTests(): void {
  test.each([
    ["wrong entry", (value: MathJaxModuleInspectionInput) => (value.input = "forged-entry")],
    [
      "missing entry",
      (value: MathJaxModuleInspectionInput) => {
        const entry = value.modules.find((module) => module.isEntry);
        if (!entry) throw new Error("fixture entry missing");
        entry.isEntry = false;
      },
    ],
    [
      "dynamic edge",
      (value: MathJaxModuleInspectionInput) =>
        secondMathJaxModule(value).dynamicallyImportedIds.push("forged"),
    ],
    [
      "external edge",
      (value: MathJaxModuleInspectionInput) => (secondMathJaxModule(value).isExternal = true),
    ],
    [
      "global drift",
      (value: MathJaxModuleInspectionInput) => {
        value.output.code = value.output.code.replace(
          "katanaRunMathJaxRuntime",
          "katanaRunMathJaxRuntimX",
        );
      },
    ],
    [
      "source content drift",
      (value: MathJaxModuleInspectionInput) => {
        const map = value.output.map as { sources: string[]; sourcesContent: string[] };
        const index = map.sources.findIndex((source) => source.endsWith("render_mathjax.js"));
        if (index < 0) throw new Error("fixture render source missing");
        map.sourcesContent[index] += "\nforged";
      },
    ],
    [
      "asset map drift",
      (value: MathJaxModuleInspectionInput) => {
        const source = value.sourceMapAsset.source;
        if (typeof source !== "string") throw new Error("fixture source asset is not text");
        const map = JSON.parse(source) as Record<string, unknown>;
        map.file = "forged.js";
        value.sourceMapAsset.source = JSON.stringify(map);
      },
    ],
    [
      "same-length output body drift",
      (value: MathJaxModuleInspectionInput) => {
        const index = value.output.code.length - 1;
        const current = value.output.code[index];
        if (current === undefined) throw new Error("fixture output code missing");
        value.output.code = `${value.output.code.slice(0, index)}${current === ";" ? ":" : ";"}`;
      },
    ],
    [
      "vendor module code drift",
      (value: MathJaxModuleInspectionInput) => {
        const module = secondMathJaxModule(value);
        if (module.code === null) throw new Error("fixture vendor module code missing");
        module.code = `${module.code.slice(0, -1)}${module.code.endsWith(";") ? ":" : ";"}`;
      },
    ],
    [
      "valid vendor static edge drift",
      (value: MathJaxModuleInspectionInput) => {
        const module = value.modules.find((candidate) => candidate.importedIds.length > 0);
        if (!module) throw new Error("fixture imported module missing");
        const replacement = value.modules.find(
          (candidate) => candidate.id !== module.importedIds[0],
        );
        if (!replacement) throw new Error("fixture replacement module missing");
        module.importedIds[0] = replacement.id;
      },
    ],
    [
      "reverse importer drift",
      (value: MathJaxModuleInspectionInput) => {
        const module = value.modules.find((candidate) => candidate.importers.length > 0);
        if (!module) throw new Error("fixture importer missing");
        const importers = [...module.importers].reverse();
        module.importers =
          importers.length > 1 ? importers : [...importers, importers[0] ?? "forged"];
      },
    ],
    [
      "output module metadata drift",
      (value: MathJaxModuleInspectionInput) => {
        const id = Object.keys(value.output.modules)[0];
        if (id === undefined) throw new Error("fixture output metadata missing");
        value.output.modules[id] = { forged: true };
      },
    ],
    [
      "module count drift",
      (value: MathJaxModuleInspectionInput) => {
        value.output.modules = Object.fromEntries(Object.entries(value.output.modules).slice(1));
      },
    ],
    [
      "compatible duplicate map source",
      (value: MathJaxModuleInspectionInput) => {
        const map = value.output.map as { sources: string[]; sourcesContent: string[] };
        const source = map.sources[0];
        const content = map.sourcesContent[0];
        if (source === undefined || content === undefined)
          throw new Error("fixture map source missing");
        map.sources[1] = source;
        map.sourcesContent[1] = content;
      },
    ],
  ])("MathJax adapter rejects %s", async (_name, mutate) => {
    const value = await mathJaxInspectionCopy();
    mutate(value);
    await expect(
      canonicalMathJaxInspector().then((inspector) => inspector.inspect(value)),
    ).rejects.toThrow();
  });
}
