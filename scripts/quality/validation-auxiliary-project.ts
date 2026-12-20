import { expect, test } from "bun:test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  javaScriptTypeReader,
  strictJavaScriptProject,
  typeProjectNames,
} from "./owned-type-projects";
import { fixtures } from "./validation-fixture-state";

export const auxiliaryStrictOptions = {
  target: "ES2024",
  module: "ESNext",
  moduleResolution: "Bundler",
  lib: ["ES2024"],
  types: [],
  strict: true,
  noImplicitAny: true,
  strictNullChecks: true,
  noUnusedLocals: true,
  noUnusedParameters: true,
  useUnknownInCatchVariables: true,
  noUncheckedIndexedAccess: true,
  exactOptionalPropertyTypes: true,
  allowJs: true,
  checkJs: true,
  noEmit: true,
};

export function auxiliaryTypeFixture() {
  const root = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), "auxiliary-type-project-")));
  fixtures.push(root);
  fs.mkdirSync(path.join(root, "scripts"));
  const pkg = { scripts: { typecheck: "tsc --noEmit && tsc --noEmit -p scripts/aux.json" } };
  fs.writeFileSync(path.join(root, "package.json"), JSON.stringify(pkg));
  fs.writeFileSync(path.join(root, "bun.lock"), "fixture-lock");
  fs.writeFileSync(path.join(root, "scripts/helper.js"), "export const helper = 1;\n");
  fs.writeFileSync(path.join(root, "scripts/tool.ts"), "export const tool = 1;\n");
  fs.writeFileSync(
    path.join(root, "tsconfig.json"),
    JSON.stringify({ compilerOptions: auxiliaryStrictOptions, files: ["scripts/tool.ts"] }),
  );
  fs.writeFileSync(
    path.join(root, "scripts/aux.json"),
    JSON.stringify({ compilerOptions: auxiliaryStrictOptions, files: ["helper.js"] }),
  );
  return { root, pkg, tracked: new Set(["tsconfig.json", "scripts/aux.json"]) };
}
function rejectedProject(kind: string) {
  const config =
    kind === "external"
      ? { files: ["../../outside.js"] }
      : kind === "cycle"
        ? { extends: "./aux.json", files: ["helper.js"] }
        : {
            compilerOptions: { ...auxiliaryStrictOptions, checkJs: kind !== "unchecked" },
            files: [kind === "omitted" ? "tool.ts" : "helper.js"],
          };
  return config;
}

export function validationAuxiliaryProject(): void {
  test("auxiliary TypeScript projects preserve exact supported dispatch and reject unknown options", () => {
    expect(
      typeProjectNames({
        scripts: { typecheck: "tsc --noEmit && tsc -p scripts/aux.json --noEmit" },
      }),
    ).toEqual(["tsconfig.json", "scripts/aux.json"]);
    for (const command of [
      undefined,
      "",
      "tsc",
      "tsc --noEmit --skipLibCheck",
      "tsc --noEmit -p a.json -p b.json",
      "tsc --noEmit; true",
      "bunx tsc --noEmit",
    ])
      expect(() => typeProjectNames({ scripts: { typecheck: command } })).toThrow();
  });

  test("auxiliary TypeScript project uses actual compiler files and rejects strict weakening", () => {
    const fixture = auxiliaryTypeFixture();
    const typed = javaScriptTypeReader(fixture.root, fixture.pkg, fixture.tracked);
    expect(typed("scripts/helper.js")).toBe(true);
    expect(typed("scripts/helper.js")).toBe(true);
    for (const flag of [
      "strict",
      "noImplicitAny",
      "strictNullChecks",
      "noUnusedLocals",
      "noUnusedParameters",
      "useUnknownInCatchVariables",
      "noUncheckedIndexedAccess",
      "exactOptionalPropertyTypes",
      "allowJs",
      "checkJs",
      "noEmit",
    ])
      expect(strictJavaScriptProject({ ...auxiliaryStrictOptions, [flag]: false })).toBe(false);
    for (const flag of ["skipLibCheck", "skipDefaultLibCheck", "noCheck"])
      expect(strictJavaScriptProject({ ...auxiliaryStrictOptions, [flag]: true })).toBe(false);
  });

  test.each(["scripts/aux.json", "package.json", "bun.lock", "scripts/helper.js"])(
    "auxiliary TypeScript snapshot rejects changed input %s",
    (file) => {
      const fixture = auxiliaryTypeFixture();
      const typed = javaScriptTypeReader(fixture.root, fixture.pkg, fixture.tracked);
      expect(typed("scripts/helper.js")).toBe(true);
      fs.appendFileSync(path.join(fixture.root, file), " ");
      expect(() => typed("scripts/helper.js")).toThrow("TypeScript snapshot input changed");
    },
  );

  test.each(["unregistered", "omitted", "unchecked", "untracked", "external", "cycle"])(
    "auxiliary TypeScript project rejects %s source authority",
    (kind) => {
      const fixture = auxiliaryTypeFixture();
      if (kind === "unregistered") fixture.pkg.scripts.typecheck = "tsc --noEmit";
      if (kind === "untracked") fixture.tracked.delete("scripts/aux.json");
      const config = rejectedProject(kind);
      fs.writeFileSync(path.join(fixture.root, "scripts/tool.ts"), "export const other = 1;\n");
      fs.writeFileSync(path.join(fixture.root, "scripts/aux.json"), JSON.stringify(config));
      const typed = javaScriptTypeReader(fixture.root, fixture.pkg, fixture.tracked);
      if (["untracked", "external", "cycle"].includes(kind))
        expect(() => typed("scripts/helper.js")).toThrow();
      else expect(typed("scripts/helper.js")).toBe(false);
    },
  );
}
