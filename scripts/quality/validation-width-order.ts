import { test } from "bun:test";
import { expectNativeWidthRegistrationRejected } from "./validation-width-fixture";
import {
  managedFullCompareNextTestPath,
  managedFullComparePreviousTestPath,
  managedFullCompareTestPath,
  mathJaxUnusedTestPath,
  nativeWidthHashTestPath,
} from "./validation-width-paths";

export function moveNativeWidthToFirstTestCommand(body: string): string {
  const lines = body.split("\n");
  const nativeIndex = lines.findIndex((line) => line.includes(nativeWidthHashTestPath));
  if (nativeIndex < 0) throw new Error("canonical NativeWidth command location missing");
  const nativeLine = lines[nativeIndex];
  if (!nativeLine) throw new Error("canonical NativeWidth command missing");
  const explicitNativePath = `./${nativeWidthHashTestPath}`;
  const withoutNative = nativeLine.replace(` ${explicitNativePath}`, "");
  if (withoutNative === nativeLine) throw new Error("NativeWidth token is not a final argument");
  const commandStart = nativeLine.indexOf("./");
  if (commandStart < 0) throw new Error("canonical Bun test command missing");
  lines[nativeIndex] = withoutNative;
  lines.unshift(`${nativeLine.slice(0, commandStart)}${explicitNativePath}`);
  return lines.join("\n");
}
export function validationWidthOrder(): void {
  test("NativeWidth route rejects a duplicated SVG bbox regression registration", () => {
    expectNativeWidthRegistrationRejected(
      (body) =>
        body.replace(
          ` ./${managedFullComparePreviousTestPath}`,
          ` ./${managedFullComparePreviousTestPath} ./${managedFullComparePreviousTestPath}`,
        ),
      "runtime-asset-script-other-run",
    );
  });

  test.each([
    ["missing", (body: string) => body.replace(` ./${nativeWidthHashTestPath}`, "")],
    [
      "changed",
      (body: string) =>
        body.replace(
          nativeWidthHashTestPath,
          "./scripts/runtime-bundles/unreviewed-native-width_test.ts",
        ),
    ],
    [
      "doubled",
      (body: string) =>
        body.replace(
          nativeWidthHashTestPath,
          `./${nativeWidthHashTestPath} ./${nativeWidthHashTestPath}`,
        ),
    ],
    [
      "reordered",
      (body: string) =>
        body.replace(
          `./${mathJaxUnusedTestPath} ./${nativeWidthHashTestPath}`,
          `./${nativeWidthHashTestPath} ./${mathJaxUnusedTestPath}`,
        ),
    ],
    ["unexpected command", (body: string) => `${body}\nbun -e 'process.exit(0)'`],
    ["moved to an earlier command", moveNativeWidthToFirstTestCommand],
  ] as const)("NativeWidth route rejects %s focused-registration drift", (_name, mutate) => {
    expectNativeWidthRegistrationRejected(mutate);
  });

  test.each([
    ["missing", (body: string) => body.replace(` ./${managedFullCompareTestPath}`, "")],
    [
      "changed",
      (body: string) =>
        body.replace(managedFullCompareTestPath, "./scripts/mermaid/unreviewed-managed-test.ts"),
    ],
    [
      "duplicated",
      (body: string) =>
        body.replace(
          ` ./${managedFullCompareTestPath}`,
          ` ./${managedFullCompareTestPath} ./${managedFullCompareTestPath}`,
        ),
    ],
    [
      "moved away from its canonical neighbors",
      (body: string) =>
        body.replace(
          `./${managedFullComparePreviousTestPath} ./${managedFullCompareTestPath} ./${managedFullCompareNextTestPath}`,
          `./${managedFullCompareTestPath} ./${managedFullComparePreviousTestPath} ./${managedFullCompareNextTestPath}`,
        ),
    ],
  ] as const)("NativeWidth route rejects managed full-compare registration %s", (_name, mutate) => {
    expectNativeWidthRegistrationRejected(mutate, "runtime-asset-script-other-run");
  });
}
