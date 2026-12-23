import fs from "node:fs";
import type { z } from "zod";
import { checkHarnessContract, declaredValidationCode } from "./harness-contract";
import { moonRunContract } from "./moon-run-contract";
import { readJson, repositorySnapshot } from "./moon-run-repository";
import type { moonEntry } from "./moon-run-schema";
import { verifyMoonRun } from "./moon-run-verification";

export { resolveRepositoryCode } from "./moon-run-repository";
export {
  runtimeBundleCacheActionAuthorized,
  validateRuntimeBundleCacheArray,
  validateRuntimeBundleCacheBlob,
} from "./moon-runtime-bundle";
export { moonRunContract, repositorySnapshot, verifyMoonRun };

if (import.meta.main) {
  const root = fs.realpathSync(process.cwd());
  if (process.argv[2] === "--verify-moon-run") {
    if (process.argv.length !== 3) throw new Error("unexpected Moon verification arguments");
    const request: unknown = JSON.parse(await Bun.stdin.text());
    console.log(JSON.stringify(verifyMoonRun(root, request)));
    process.exit(0);
  }
  const declared: string[] = [];
  let entry: z.infer<typeof moonEntry> = "coverage";
  for (let index = 2; index < process.argv.length; index += 2) {
    const flag = process.argv[index];
    const value = process.argv[index + 1];
    if (!value) throw new Error(`missing value for ${flag}`);
    if (flag === "--validation-config")
      declared.push(...declaredValidationCode(readJson(root, value)));
    else if (flag === "--moon-entry" && value === "runtime-bundle-check") entry = value;
    else if (flag === "--code-path") declared.push(value);
    else throw new Error(`unknown option: ${flag}`);
  }
  const errors = checkHarnessContract(repositorySnapshot(root, declared));
  console.log(
    JSON.stringify(
      {
        schema: 1,
        staticContractOnly: true,
        errors,
        moonRunContract: moonRunContract(root, entry),
      },
      null,
      2,
    ),
  );
  if (errors.length) process.exitCode = 1;
}
