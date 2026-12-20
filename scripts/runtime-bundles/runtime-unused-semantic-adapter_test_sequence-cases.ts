import { expect, test } from "bun:test";

import { sequenceVmFixture } from "./runtime-unused-semantic-adapter_test_sequence-fixture";

const sequenceVmShapeNegatives: readonly [string, string, string][] = [
  [
    "different context",
    'runInContext("katanaNormalizeSequenceActivationSvg", context)',
    'runInContext("katanaNormalizeSequenceActivationSvg", createContext({}))',
  ],
  [
    "wrong literal",
    '"katanaNormalizeSequenceActivationSvg"',
    '"katanaNormalizeSequenceActivationSvgMissing"',
  ],
  [
    "escaped literal",
    '"katanaNormalizeSequenceActivationSvg"',
    '"katanaNormalizeSequenceActivationSv\\u0067"',
  ],
  [
    "result is not called",
    '(runInContext("katanaNormalizeSequenceActivationSvg", context) as SvgNormalizer)(svg)',
    '(runInContext("katanaNormalizeSequenceActivationSvg", context) as SvgNormalizer)',
  ],
  ["missing load", "runInContext(SEQUENCE_FIXES, context);", ""],
  [
    "extra VM script between load and lookup",
    "runInContext(SEQUENCE_FIXES, context);",
    'runInContext(SEQUENCE_FIXES, context); runInContext("delete globalThis.katanaNormalizeSequenceActivationSvg", context);',
  ],
  [
    "wrong load path",
    "../../crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/svg_sequence_activation_fixes.js",
    "../../crates/katana-render-runtime/src/markdown/mermaid_renderer/js_runtime/other.js",
  ],
  ["wrong encoding", '"utf8"', '"utf16le"'],
  ["shadow context", "const context = createContext({});", "const context = {};"],
  [
    "context write",
    "const context = createContext({});",
    "const context = createContext({}); context = createContext({});",
  ],
];
for (const [name, before, after] of sequenceVmShapeNegatives)
  test(`sequence VM fails closed: ${name}`, () => {
    const item = sequenceVmFixture((code) => code.replace(before, after));
    expect(() => item.context()).toThrow();
  });

const sequenceVmSymbolNegatives: readonly [string, (code: string) => string, string][] = [
  [
    "VM module differs",
    (code) => code.replace('from "node:vm"', 'from "./fake-vm"'),
    "sequence VM actual import module differs",
  ],
  [
    "local VM shadow",
    (code) =>
      code.replace(
        'import { createContext, runInContext } from "node:vm";',
        'import { createContext } from "node:vm"; function runInContext(...args: unknown[]) { return args[0]; }',
      ),
    "unknown sequence VM import/SDK namespace shape",
  ],
  [
    "FS module differs",
    (code) => code.replace('from "node:fs"', 'from "./fake-fs"'),
    "sequence VM actual import module differs",
  ],
  [
    "imported VM write",
    (code) => `${code}\nrunInContext = () => "";`,
    "sequence VM imported binding write/unknown use",
  ],
  [
    "loaded binding write",
    (code) => `${code}\nSEQUENCE_FIXES = "";`,
    "sequence VM source binding write/unknown use",
  ],
];
for (const [name, rewrite, reason] of sequenceVmSymbolNegatives)
  test(`sequence VM real SDK rejects: ${name}`, () => {
    const item = sequenceVmFixture(rewrite);
    expect(() => item.prepare().run()).toThrow(reason);
  });
