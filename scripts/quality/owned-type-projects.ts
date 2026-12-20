import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import type { z } from "zod";
import {
  inspectMathJaxDeclarations,
  MATHJAX_DECL_PROFILE,
  MATHJAX_TYPE_PROFILE,
} from "./mathjax-declaration-contract";
import {
  typeAuthorities,
  typeConfiguration,
  typeProjectNames,
} from "./owned-compiler-configuration";
import { compilerInputPins, fileSha256, verifyCompilerInputs } from "./owned-compiler-input";
import { safeFile } from "./owned-compiler-path";

export {
  typeAuthorities,
  typeConfiguration,
  typeProjectNames,
} from "./owned-compiler-configuration";
export { safeFile, safeRelative } from "./owned-compiler-path";
export {
  type TypeScriptToolInspectionScope,
  typeScriptToolBinding,
  typeScriptToolInspectionScope,
} from "./owned-compiler-resolver";
export function queryTypeProject(root: string, name: string) {
  const authorities = typeAuthorities(root, name);
  const config = safeFile(root, name);
  safeFile(path.resolve(import.meta.dir, "../.."), "node_modules/typescript/bin/tsc");
  // 標準型検査と同じコンパイラに選択と継承を解決させる。
  const parsed = typeConfiguration.parse(
    JSON.parse(
      execFileSync(
        process.execPath,
        [
          path.join(import.meta.dir, "../../node_modules/typescript/bin/tsc"),
          "--showConfig",
          "--project",
          config,
        ],
        {
          cwd: path.resolve(import.meta.dir, "../.."),
          encoding: "utf8",
        },
      ),
    ),
  );
  const files = parsed.files.map((file) =>
    path.relative(root, path.resolve(path.dirname(config), file)).replaceAll(path.sep, "/"),
  );
  for (const file of files) safeFile(root, file);
  return {
    name,
    files: new Set(files),
    options: parsed.compilerOptions,
    include: parsed.include ?? [],
    authorities,
  };
}

export function strictJavaScriptProject(
  options: z.infer<typeof typeConfiguration>["compilerOptions"],
): boolean {
  return (
    options.strict === true &&
    options.noImplicitAny !== false &&
    options.strictNullChecks !== false &&
    options.noUnusedLocals === true &&
    options.noUnusedParameters === true &&
    options.useUnknownInCatchVariables === true &&
    options.noUncheckedIndexedAccess === true &&
    options.exactOptionalPropertyTypes === true &&
    options.allowJs === true &&
    options.checkJs === true &&
    options.noEmit === true &&
    options.skipLibCheck !== true &&
    options.skipDefaultLibCheck !== true &&
    options.noCheck !== true
  );
}

export function javaScriptTypeReader(
  root: string,
  pkg: { scripts: { typecheck?: string | undefined } },
  tracked: ReadonlySet<string>,
) {
  const names = typeProjectNames(pkg);
  const inputs = new Map<string, string>();
  const projects = new Map<string, ReturnType<typeof queryTypeProject>>();
  const digest = (name: string) => fileSha256(safeFile(root, name));
  const pin = (name: string) => {
    const current = digest(name);
    const previous = inputs.get(name);
    if (previous !== undefined && current !== previous)
      throw new Error(`TypeScript snapshot input changed: ${name}`);
    inputs.set(name, current);
  };
  for (const name of ["package.json", "bun.lock"]) pin(name);
  const compilerPins = compilerInputPins();
  const verifyInputs = () => {
    verifyCompilerInputs(compilerPins);
    for (const name of inputs.keys()) pin(name);
  };
  const project = (name: string) => {
    const prior = projects.get(name);
    if (prior) return prior;
    for (const authority of typeAuthorities(root, name)) {
      if (!tracked.has(authority)) throw new Error(`untracked TypeScript authority: ${authority}`);
      pin(authority);
    }
    const current = queryTypeProject(root, name);
    for (const authority of current.authorities) pin(authority);
    projects.set(name, current);
    return current;
  };
  const checked = (selected: ReturnType<typeof queryTypeProject>) => {
    if (strictJavaScriptProject(selected.options)) return true;
    if (
      selected.name !== MATHJAX_TYPE_PROFILE ||
      selected.options.skipLibCheck !== true ||
      !strictJavaScriptProject({ ...selected.options, skipLibCheck: false }) ||
      !names.includes(MATHJAX_DECL_PROFILE)
    )
      return false;
    return (
      inspectMathJaxDeclarations(root, names.map(project), (name) =>
        fs.readFileSync(safeFile(root, name), "utf8"),
      ).issues.length === 0
    );
  };
  return (file: string): boolean => {
    verifyInputs();
    pin(file);
    let result = false;
    for (const name of names) {
      const selected = project(name);
      if (!selected.files.has(file)) continue;
      result = checked(selected);
      break;
    }
    verifyInputs();
    return result;
  };
}
