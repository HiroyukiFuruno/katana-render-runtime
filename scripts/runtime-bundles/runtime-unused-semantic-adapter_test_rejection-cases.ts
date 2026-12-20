import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { getLineInfo } from "acorn";
import { root } from "./runtime-unused-semantic-adapter_test_common";
import { fixture } from "./runtime-unused-semantic-adapter_test_support";

type Fixture = ReturnType<typeof fixture>;
const rejectionCases: readonly [string, (item: Fixture) => void][] = [
  [
    "fabricated context raw bytes",
    (item) => {
      const source = [...item.context.origin.raw.values()][0];
      if (source) Object.assign(source, { code: `${source.code}\n` });
    },
  ],
  [
    "source SHA",
    (item) => {
      const pin = item.manifest.sources[0];
      if (pin) pin.sourceSha256 = "0".repeat(64);
    },
  ],
  [
    "source inventory",
    (item) => {
      item.manifest.sources.pop();
    },
  ],
  [
    "map pin",
    (item) => {
      const pin = item.manifest.contexts[0];
      if (pin) pin.originSha256 = "0".repeat(64);
    },
  ],
  [
    "code pin",
    (item) => {
      const pin = item.manifest.contexts[0];
      if (pin) pin.codeSha256 = "0".repeat(64);
    },
  ],
  [
    "missing candidate",
    (item) => {
      item.manifest.candidates.pop();
    },
  ],
  [
    "stale source",
    (item) => {
      const name = item.sourcePaths[1];
      if (name) fs.appendFileSync(path.join(root, name), "\n");
    },
  ],
  [
    "unknown API",
    (item) => {
      Object.assign(item.manifest, { api: "typescript" });
    },
  ],
  [
    "different realm",
    (item) => {
      const binding = item.manifest.candidates[0]?.bindings[0];
      if (binding) binding.realm = "drawio";
    },
  ],
  [
    "UTF16 span",
    (item) => {
      const candidate = item.manifest.candidates[0];
      if (candidate) candidate.raw.start++;
    },
  ],
  [
    "generated span",
    (item) => {
      const declaration = item.manifest.candidates[0]?.bindings[0]?.declaration;
      if (declaration) declaration.generatedStart++;
    },
  ],
  [
    "missing read",
    (item) => {
      item.manifest.candidates[0]?.bindings[0]?.reads.pop();
    },
  ],
  [
    "raw category",
    (item) => {
      const diagnostic = item.report.diagnostics[0];
      if (diagnostic) diagnostic.category = "lint/correctness/noUnusedFunctionParameters";
    },
  ],
  [
    "truncated report",
    (item) => {
      item.report.summary.diagnosticsNotPrinted = 1;
    },
  ],
  [
    "wrong severity",
    (item) => {
      const diagnostic = item.report.diagnostics[0];
      if (diagnostic) diagnostic.severity = "error";
    },
  ],
  [
    "non-unused warning",
    (item) => {
      const diagnostic = item.report.diagnostics[0];
      if (diagnostic) diagnostic.category = "lint/style/noVar";
    },
  ],
];
for (const [name, mutate] of rejectionCases)
  test(`fails closed for ${name}`, () => {
    const item = fixture();
    mutate(item);
    expect(() => item.run()).toThrow();
  });

for (const [shape, consumer] of [
  ["typeof operand", "typeof candidate;"],
  ["const array element", "const selected = [candidate];"],
] as const)
  for (const [name, mutate] of rejectionCases.filter(([name]) =>
    ["source SHA", "map pin", "UTF16 span", "different realm", "missing read"].includes(name),
  ))
    test(`browser ${shape} fails closed for ${name}`, () => {
      const item = fixture(consumer),
        binding = item.manifest.candidates[0]?.bindings[0];
      if (!binding) throw new Error("missing browser read regression binding");
      binding.reads.push(item.binding(item.context.origin.assembled.lastIndexOf("candidate")));
      mutate(item);
      expect(() => item.run()).toThrow();
    });

test("summary/exit mismatch and malformed input fail closed", () => {
  for (const [report, exit] of [
    [{}, 1],
    [fixture().report, 0],
    ["{", 1],
  ] as const)
    expect(() => fixture().run(undefined, report, exit)).toThrow();
});

test("declared read in a local shadow cannot be attached to global symbol", () => {
  const item = fixture("function shadow(candidate) { return candidate(); }");
  const binding = item.manifest.candidates[0]?.bindings[0];
  if (!binding) throw new Error("missing test binding");
  const code = item.context.origin.assembled,
    at = code.lastIndexOf("candidate");
  const startInfo = getLineInfo(code, at),
    endInfo = getLineInfo(code, at + 9);
  const diagnostic = item.report.diagnostics[0];
  if (!diagnostic) throw new Error("missing test diagnostic");
  binding.reads.push({
    kind: "raw",
    ...item.context.origin.resolve(
      {
        ...diagnostic,
        location: {
          path: "@context",
          start: { line: startInfo.line, column: startInfo.column + 1 },
          end: { line: endInfo.line, column: endInfo.column + 1 },
        },
      },
      "assembled",
    ),
    generatedStart: at,
    generatedEnd: at + 9,
  });
  expect(() => item.run()).toThrow("unregistered/changed semantic read/tool");
});

test("different duplicate declaration bodies fail closed", () => {
  expect(() => fixture("function candidate() { return 2; }").run()).toThrow();
});
