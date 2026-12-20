import { expect, test } from "bun:test";
import { inspectOfficialUnusedCallbacks } from "./runtime-unused-contexts";
import { browserPrograms, browserRaw } from "./unused-browser-fixture";

export function unusedDeterminismTests(): void {
  const determinismFile = "scripts/mermaid/official-renderer-determinism.ts";
  const determinismCode = browserRaw.get(determinismFile)?.code;
  if (!determinismCode) throw new Error("missing actual determinism producer");
  const fakePage = "{ evaluate: () => Promise.resolve() }";
  test.each([
    {
      kind: "reviewed fake same-name receiver",
      change: (code: string) =>
        code
          .replace("install(page:", "install(_inputPage:")
          .replace("    return page.evaluate", `    const page=${fakePage}; return page.evaluate`),
    },
    {
      kind: "nested local shadow",
      change: (code: string) =>
        code
          .replace("    return page.evaluate", `    { const page=${fakePage}; return page.evaluate`)
          .replace("    }, CONFIG);", "    }, CONFIG); }"),
    },
    {
      kind: "same-binding reassignment",
      change: (code: string) =>
        code.replace("    return page.evaluate", `    page=${fakePage}; return page.evaluate`),
    },
    {
      kind: "same-binding compound assignment",
      change: (code: string) =>
        code.replace("    return page.evaluate", `    page ||= ${fakePage}; return page.evaluate`),
    },
    {
      kind: "same-binding update",
      change: (code: string) =>
        code.replace("    return page.evaluate", "    page++; return page.evaluate"),
    },
    {
      kind: "receiver alias",
      change: (code: string) =>
        code.replace(
          "    return page.evaluate",
          "    const receiver=page; return receiver.evaluate",
        ),
    },
    {
      kind: "type-name-only impostor",
      change: (code: string) =>
        code.replace(
          'import type { PageHandle } from "./official-renderer-types";',
          "type PageHandle = unknown;",
        ),
    },
  ])("official callback receiver rejects $kind", ({ change }) => {
    expect(() =>
      inspectOfficialUnusedCallbacks(determinismFile, change(determinismCode)),
    ).toThrow();
  });

  test("actual imported PageHandle receiver keeps surviving callback AST identities", () => {
    for (const sourcePath of [determinismFile, "scripts/mermaid/official-renderer.ts"]) {
      const code = browserRaw.get(sourcePath)?.code;
      if (!code) throw new Error("missing actual browser producer");
      const callbacks = inspectOfficialUnusedCallbacks(sourcePath, code);
      const previous = browserPrograms.filter(
        (program) => program.sourcePath === sourcePath && program.role === "callback",
      );
      for (const key of ["runtimeAstSha256", "callAstSha256"] as const) {
        const actual = callbacks.map((callback) => callback[key]);
        const expected = previous.map((program) => {
          const value = program[key];
          if (typeof value !== "string") throw new Error("missing actual callback AST identity");
          return value;
        });
        expect(actual).toEqual(expected);
      }
    }
  });
}
