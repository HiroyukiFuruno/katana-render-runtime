import { expect, test } from "bun:test";
import fs from "node:fs";
import path from "node:path";
import { z } from "zod";
import {
  MATHJAX_DECL_PROFILE,
  MATHJAX_RUNTIME,
  MATHJAX_TYPE_PROFILE,
} from "./mathjax-declaration-contract";
import { javaScriptTypeReader } from "./owned-type-projects";
import { auxiliaryTypeFixture } from "./validation-auxiliary-project";
import { write, writeJson } from "./validation-fixture-writer";
import { codes } from "./validation-inventory-issues";
import { mathJaxFixture, mathJaxFixtureProvenance } from "./validation-mathjax-config";
import { mathJaxJavaScriptReader } from "./validation-mathjax-reader";

export function validationMathjaxOptions(): void {
  test("MathJax paired declaration profile cannot be omitted", () => {
    const root = mathJaxFixture();
    const file = path.join(root, "package.json");
    const pkg = z
      .object({
        scripts: z.record(z.string(), z.string()),
        devDependencies: z.record(z.string(), z.string()),
      })
      .parse(JSON.parse(fs.readFileSync(file, "utf8")));
    pkg.scripts.typecheck =
      pkg.scripts.typecheck?.replace(` && tsc --noEmit -p ${MATHJAX_DECL_PROFILE}`, "") ?? "";
    writeJson(root, "package.json", pkg);
    expect(codes(root)).toContain(`mathjax-declaration-boundary-invalid:${MATHJAX_TYPE_PROFILE}`);
  });

  test("MathJax companion source set cannot leave owned declarations unchecked", () => {
    const root = mathJaxFixture();
    expect(mathJaxJavaScriptReader(root)(MATHJAX_RUNTIME)).toBe(true);
    const file = path.join(root, MATHJAX_DECL_PROFILE);
    const cfg = z
      .object({ compilerOptions: z.record(z.string(), z.unknown()), files: z.array(z.string()) })
      .parse(JSON.parse(fs.readFileSync(file, "utf8")));
    // 空配列はコンパイラ自身が拒否する。有効だが別の宣言だけを読む設定も拒否する。
    cfg.files = [];
    writeJson(root, MATHJAX_DECL_PROFILE, cfg);
    expect(() => mathJaxJavaScriptReader(root)(MATHJAX_RUNTIME)).toThrow(
      expect.objectContaining({ status: 1, stdout: expect.stringContaining("TS18002") }),
    );
    write(root, "scripts/quality/unrelated.d.ts", "declare const other: string;\n");
    cfg.files = ["unrelated.d.ts"];
    writeJson(root, MATHJAX_DECL_PROFILE, cfg);
    expect(mathJaxJavaScriptReader(root)(MATHJAX_RUNTIME)).toBe(false);
  });

  test.each(["skipLibCheck", "skipDefaultLibCheck", "noCheck"] as const)(
    "ordinary TypeScript profile rejects %s",
    (flag) => {
      const fixture = auxiliaryTypeFixture();
      const baseline = javaScriptTypeReader(fixture.root, fixture.pkg, fixture.tracked);
      expect(baseline("scripts/helper.js")).toBe(true);
      const config = z
        .object({ compilerOptions: z.record(z.string(), z.unknown()), files: z.array(z.string()) })
        .parse(JSON.parse(fs.readFileSync(path.join(fixture.root, "scripts/aux.json"), "utf8")));
      writeJson(fixture.root, "scripts/aux.json", {
        ...config,
        compilerOptions: { ...config.compilerOptions, [flag]: true },
      });
      const afterMutation = javaScriptTypeReader(fixture.root, fixture.pkg, fixture.tracked);
      expect(afterMutation("scripts/helper.js")).toBe(false);
    },
  );

  test("MathJax extra owned declarations and inherited ordinary skipping reject", () => {
    const root = mathJaxFixture();
    const profile = path.join(root, MATHJAX_TYPE_PROFILE);
    const cfg = z
      .object({ compilerOptions: z.record(z.string(), z.unknown()), files: z.array(z.string()) })
      .parse(JSON.parse(fs.readFileSync(profile, "utf8")));
    write(root, "scripts/extra-owned.d.ts", "interface OwnedPoison { value: MissingOwnedType; }\n");
    cfg.files.push("../extra-owned.d.ts");
    writeJson(root, MATHJAX_TYPE_PROFILE, cfg);
    expect(codes(root)).toContain(`mathjax-declaration-boundary-invalid:${MATHJAX_TYPE_PROFILE}`);
    writeJson(root, "scripts/ordinary-parent.json", { compilerOptions: { skipLibCheck: true } });
    const ordinary = z
      .object({
        compilerOptions: z.record(z.string(), z.unknown()),
        include: z.array(z.string()).optional(),
      })
      .parse(JSON.parse(fs.readFileSync(path.join(root, "tsconfig.json"), "utf8")));
    writeJson(root, "tsconfig.json", { ...ordinary, extends: "./scripts/ordinary-parent.json" });
    expect(codes(root)).toContain("type-project-declaration-skipping:tsconfig.json");
  });

  test("MathJax vendor symlink cannot inherit the official exception", () => {
    const root = mathJaxFixture();
    const vendor = mathJaxFixtureProvenance.declarations[0]?.path;
    if (!vendor) throw new Error("MathJax declaration fixture missing");
    const file = path.join(root, vendor);
    const saved = `${file}.saved`;
    fs.renameSync(file, saved);
    fs.symlinkSync(saved, file);
    expect(codes(root)).toContain(`mathjax-declaration-boundary-invalid:${MATHJAX_TYPE_PROFILE}`);
  });
}
