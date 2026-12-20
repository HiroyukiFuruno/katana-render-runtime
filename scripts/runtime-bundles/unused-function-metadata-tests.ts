import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import { nodeFunctionUnusedContext } from "./runtime-unused-contexts";
import { BrowserUnusedOrigin } from "./runtime-unused-origin";
import {
  functionOrigin,
  functionRaw,
  functionRoot,
  functionRoute,
} from "./unused-function-fixture";

export function unusedFunctionMetadataTests(): void {
  test.each(functionRoute)("node Function refuses absent physical %s", (name) => {
    const file = path.join(functionRoot, name);
    const backup = `${file}.missing`;
    fs.renameSync(file, backup);
    try {
      expect(() => nodeFunctionUnusedContext(functionRoot, new Map())).toThrow();
    } finally {
      fs.renameSync(backup, file);
    }
  });

  test.each(["callerRange", "callAstSha256", "runtimeAstSha256", "consumerRoute"] as const)(
    "node Function Origin rejects stale %s provenance independently of valid code/map",
    (field) => {
      const changed = functionOrigin.programs.map((program) => {
        if (field === "callerRange")
          return {
            ...program,
            callerRange: {
              sourcePath: functionRoute[0] ?? "",
              sourceSha256: "0".repeat(64),
              start: 0,
              end: 1,
            },
          };
        if (field === "consumerRoute") return { ...program, consumerRoute: [] };
        return { ...program, [field]: "0".repeat(64) };
      });
      expect(
        () =>
          new BrowserUnusedOrigin(
            functionOrigin.assembled,
            functionOrigin.map,
            changed,
            functionRaw,
            "node-function",
          ),
      ).toThrow();
    },
  );

  test.each(["callerRange", "callAstSha256", "runtimeAstSha256", "consumerRoute"] as const)(
    "node Function Origin rejects missing %s provenance",
    (field) => {
      const changed = functionOrigin.programs.map((program) => ({ ...program }));
      const first = changed[0];
      if (!first) throw new Error("missing Function program");
      Reflect.deleteProperty(first, field);
      expect(
        () =>
          new BrowserUnusedOrigin(
            functionOrigin.assembled,
            functionOrigin.map,
            changed,
            functionRaw,
            "node-function",
          ),
      ).toThrow();
    },
  );

  test.each(["missing-source", "caller-code", "shadow-code", "resource-code"])(
    "node Function Origin rejects %s even with stale source SHA/metadata",
    (kind) => {
      const raw = new Map(functionRaw);
      const name = functionRoute[kind === "resource-code" ? 1 : 0] ?? "";
      const source = raw.get(name);
      if (!source) throw new Error("missing Function source");
      const changed =
        kind === "caller-code"
          ? source.code.replace("  install();", "  changed();")
          : kind === "shadow-code"
            ? source.code.replace(
                "  const install = new Function(",
                "  const Function = null;\n  const install = new Function(",
              )
            : `${source.code}\n// source changed`;
      if (kind === "missing-source") raw.delete(name);
      else raw.set(name, { ...source, code: changed });
      const value = z
        .object({ sources: z.array(z.string()), sourcesContent: z.array(z.string()) })
        .passthrough()
        .parse(JSON.parse(functionOrigin.map));
      const index = value.sources.indexOf(name);
      if (index < 0) throw new Error("missing mapped physical source");
      value.sourcesContent[index] = changed;
      expect(
        () =>
          new BrowserUnusedOrigin(
            functionOrigin.assembled,
            JSON.stringify(value),
            functionOrigin.programs,
            raw,
            "node-function",
          ),
      ).toThrow();
    },
  );
}
