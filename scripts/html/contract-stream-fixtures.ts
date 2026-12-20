import fs from "node:fs";

export const nativeUnitCaller = "scripts/mermaid/native-cli-process_test.ts";

export const nativeUnitWrapper = "scripts/mermaid/native-cli-process.ts";

export function actualNativeUnitSources() {
  return {
    caller: fs.readFileSync(nativeUnitCaller, "utf8"),
    wrapper: fs.readFileSync(nativeUnitWrapper, "utf8"),
  };
}
