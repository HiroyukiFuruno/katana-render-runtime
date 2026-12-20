import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";

import { z } from "zod";
import { sequenceVmPaths } from "./runtime-unused-origin";
import { sequenceVmFixture } from "./runtime-unused-semantic-adapter_test_sequence-fixture";

for (const module of ["vm", "fs"] as const)
  test(`sequence VM rejects actual fake ${module} despite SDK dts reexport`, async () => {
    const item = sequenceVmFixture((code) =>
        code.replace(`from "node:${module}"`, `from "./fake-${module}"`),
      ),
      folder = path.join(item.selectedRoot, path.dirname(sequenceVmPaths[1]));
    const exported = module === "vm" ? "createContext, runInContext" : "readFileSync";
    fs.writeFileSync(
      path.join(folder, `fake-${module}.d.ts`),
      `export { ${exported} } from "node:${module}";`,
    );
    fs.writeFileSync(
      path.join(folder, `fake-${module}.js`),
      module === "vm"
        ? 'export const createContext=()=>({}); export const runInContext=()=>()=>"FAKE";'
        : 'export const readFileSync=()=>"not actual source";',
    );
    const actualModule: unknown = await import(path.join(folder, `fake-${module}.js`));
    const exports = z.record(z.string(), z.unknown()).parse(actualModule),
      method = exports[module === "vm" ? "runInContext" : "readFileSync"];
    if (typeof method !== "function") throw new Error("missing actual fake SDK method");
    const actualValue: unknown = method();
    if (module === "vm") {
      expect(typeof actualValue).toBe("function");
      if (typeof actualValue !== "function") throw new Error("fake VM did not return function");
      expect(actualValue()).toBe("FAKE");
    } else expect(actualValue).toBe("not actual source");
    const prepared = item.prepare();
    expect(() => prepared.run()).toThrow("sequence VM actual import module differs");
  });
