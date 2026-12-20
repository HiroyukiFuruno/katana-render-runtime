import { expect, test } from "bun:test";
import { fixture } from "./contract-base-fixtures";
import { checkHarnessContract } from "./harness-contract";

export function contractJavascriptScope(): void {
  test.each([true, false, undefined])(
    "uses actual strict project membership %s rather than root globs",
    (typed) => {
      const snapshot = fixture();
      const name = "scripts/html/helper.js";
      snapshot.codeFiles.push(name);
      snapshot.tracked.add(name);
      snapshot.biomeIncludes.push("scripts/**/*.js");
      snapshot.typeIncludes.push("scripts/**/*.js");
      snapshot.javaScriptTyped = () => typed === true;
      expect(checkHarnessContract(snapshot).includes(`type scope missing: ${name}`)).toBe(
        typed !== true,
      );
    },
  );

  test("reports failed compiler authority without accepting JavaScript scope", () => {
    const snapshot = fixture();
    snapshot.declaredCode.push("scripts/html/helper.js");
    snapshot.javaScriptTyped = () => {
      throw new Error("changed compiler input");
    };
    expect(checkHarnessContract(snapshot)).toContain(
      "TypeScript project authority unavailable: scripts/html/helper.js: Error: changed compiler input",
    );
  });

  test("retains TypeScript include/exclude rejection despite auxiliary JavaScript reader", () => {
    const snapshot = fixture();
    snapshot.javaScriptTyped = () => true;
    snapshot.typeExcludes.push("scripts/html/helper.ts");
    expect(checkHarnessContract(snapshot)).toContain("type scope missing: scripts/html/helper.ts");
  });
}
