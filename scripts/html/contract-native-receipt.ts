import { expect, test } from "bun:test";
import { validateReceiptOutput } from "./moon-run-native";

const receipt = (producer: "root" | "performance") =>
  JSON.stringify({
    schema: "krr-native-local-coverage-collection-receipt-v2",
    valid: true,
    cacheable: true,
    producer,
  });

export function contractNativeReceipt(): void {
  test.each(["root", "performance"] as const)(
    "native receipt accepts exactly one valid %s record amid Moon progress",
    (producer) => {
      expect(() =>
        validateReceiptOutput(`moon: running\n${receipt(producer)}\nmoon: complete\n`, producer),
      ).not.toThrow();
    },
  );

  test.each([
    ["v1", receipt("root").replace("-v2", "-v1")],
    ["extra key", `${receipt("root").slice(0, -1)},"extra":true}`],
    ["invalid valid flag", receipt("root").replace('"valid":true', '"valid":false')],
    ["invalid cacheable flag", receipt("root").replace('"cacheable":true', '"cacheable":false')],
    ["producer mismatch", receipt("performance")],
    ["missing producer", receipt("root").replace(',"producer":"root"', "")],
    ["broken JSON", '{"schema":"krr-native-local-coverage-collection-receipt-v2"'],
  ] as const)("native receipt rejects %s", (_name, output) => {
    expect(() => validateReceiptOutput(output, "root")).toThrow();
  });

  test.each([
    ["missing", "moon: complete\n"],
    ["duplicate", `${receipt("root")}\n${receipt("root")}`],
  ] as const)("native receipt rejects %s records", (_name, output) => {
    expect(() => validateReceiptOutput(output, "root")).toThrow();
  });
}
