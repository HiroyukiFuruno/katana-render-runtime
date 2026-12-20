import { expect, test } from "bun:test";

import { sequenceVmFixture } from "./runtime-unused-semantic-adapter_test_sequence-fixture";

const sequenceVmSdkMutationNegatives: readonly [
  string,
  (code: string) => string,
  string,
  "context" | "sdk",
][] = [
  [
    "unknown bun module",
    (code) => code.replace('from "bun:test"', 'from "./fake-bun"'),
    "unknown sequence VM import/SDK namespace shape",
    "context",
  ],
  [
    "unknown crypto module",
    (code) => code.replace('from "node:crypto"', 'from "./fake-crypto"'),
    "unknown sequence VM import/SDK namespace shape",
    "context",
  ],

  [
    "local URL shadow",
    (code) =>
      code.replace(
        "const SEQUENCE_FIXES",
        'class URL extends globalThis.URL { constructor(_input:string,_base:string) {super("file:///tmp/not-the-pinned-sequence.js");} }\nconst SEQUENCE_FIXES',
      ),
    "sequence VM URL constructor is not current builtin",
    "sdk",
  ],
  [
    "global URL write",
    (code) => `${code}\nglobalThis.URL = class extends globalThis.URL {};`,
    "sequence VM builtin URL write/unknown use",
    "sdk",
  ],
  [
    "URL property write",
    (code) => `${code}\nURL.prototype.toString = () => "fake";`,
    "sequence VM builtin URL write/unknown use",
    "sdk",
  ],
  [
    "VM method property write",
    (code) => `${code}\nrunInContext.call = () => "fake";`,
    "sequence VM imported binding write/unknown use",
    "sdk",
  ],
  [
    "FS method property write",
    (code) => `${code}\nreadFileSync.call = () => "fake";`,
    "sequence VM imported binding write/unknown use",
    "sdk",
  ],
  [
    "additional VM namespace write",
    (code) => `import * as vm from "node:vm";\n${code}\nvm.runInContext = () => "fake";`,
    "unknown sequence VM import/SDK namespace shape",
    "context",
  ],
  [
    "additional VM default write",
    (code) => `import vm from "node:vm";\n${code}\nvm.runInContext = () => "fake";`,
    "unknown sequence VM import/SDK namespace shape",
    "context",
  ],
  [
    "require SDK write",
    (code) => `${code}\nrequire("node:vm").runInContext = () => "fake";`,
    "unknown sequence VM dynamic SDK loader",
    "context",
  ],
  [
    "dynamic import SDK write",
    (code) => `${code}\nimport("node:vm").then(vm=>vm.runInContext = () => "fake");`,
    "unknown sequence VM dynamic SDK loader",
    "context",
  ],
  [
    "builtin SDK loader write",
    (code) => `${code}\nprocess.getBuiltinModule("vm").runInContext = () => "fake";`,
    "unknown sequence VM dynamic SDK loader",
    "context",
  ],
];
for (const [name, rewrite, reason, phase] of sequenceVmSdkMutationNegatives)
  test(`sequence VM bounded SDK mutation rejects: ${name}`, () => {
    const item = sequenceVmFixture(rewrite);
    if (phase === "context") expect(() => item.context()).toThrow(reason);
    else {
      const prepared = item.prepare();
      expect(() => prepared.run()).toThrow(reason);
    }
  });
