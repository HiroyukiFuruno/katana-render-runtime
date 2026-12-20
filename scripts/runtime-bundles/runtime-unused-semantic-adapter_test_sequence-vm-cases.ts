import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import type { RuntimeUnusedContext } from "./runtime-unused-contexts";
import { BrowserUnusedOrigin, sequenceVmPaths } from "./runtime-unused-origin";
import {
  inspectSharedUnusedSemantics,
  semanticContextPin,
} from "./runtime-unused-semantic-adapter";
import { root } from "./runtime-unused-semantic-adapter_test_common";
import { sequenceVmFixture } from "./runtime-unused-semantic-adapter_test_sequence-fixture";
import { fixture } from "./runtime-unused-semantic-adapter_test_support";

for (const name of [
  "caller drift",
  "producer drift",
  "caller symlink",
  "stale map",
  "unbound read",
  "wrong read span",
] as const)
  test(`sequence VM physical pin rejects: ${name}`, () => {
    const item = sequenceVmFixture(),
      prepared = item.prepare();
    const caller = path.join(item.selectedRoot, sequenceVmPaths[1]),
      producer = path.join(item.selectedRoot, sequenceVmPaths[0]);
    if (name === "caller drift") fs.appendFileSync(caller, "\n// changed");
    if (name === "producer drift") fs.appendFileSync(producer, "\n// changed");
    if (name === "caller symlink") {
      fs.renameSync(caller, `${caller}.old`);
      fs.symlinkSync(`${caller}.old`, caller);
    }
    if (name === "stale map") {
      if (!(prepared.selected.origin instanceof BrowserUnusedOrigin))
        throw new Error("missing VM origin");
      Object.assign(prepared.selected.origin, { map: "{}" });
      prepared.manifest.contexts = [semanticContextPin(prepared.selected, "assembled")];
    }
    const binding = prepared.manifest.candidates[0]?.bindings[0];
    if (!binding) throw new Error("missing VM binding");
    if (name === "unbound read") binding.reads = [];
    if (name === "wrong read span") {
      const read = binding.reads[0];
      if (read) read.generatedStart++;
    }
    expect(() => prepared.run()).toThrow();
  });

test("sequence VM realm cannot reuse unbound classic Origin reads", () => {
  const item = fixture();
  const context: RuntimeUnusedContext = { ...item.context, name: "sequence-vm-test" };
  item.manifest.contexts = [semanticContextPin(context, "assembled")];
  const binding = item.manifest.candidates[0]?.bindings[0];
  if (!binding) throw new Error("missing classic fixture binding");
  binding.realm = "sequence-vm-test";
  expect(() =>
    inspectSharedUnusedSemantics(
      root,
      path.join(item.directory, "semantic"),
      [context],
      item.report,
      1,
      item.manifest,
    ),
  ).toThrow("sequence VM realm requires finite owned projection");
});
