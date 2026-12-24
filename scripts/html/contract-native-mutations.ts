import { expect, test } from "bun:test";
import { nativeConsumerMutations, nativeHtmlSourceFixture } from "./contract-native-fixtures";

export function contractNativeMutations(): void {
  test.each(["=", "*", "0.0.0"])("native Cargo rejects an invalid HTML requirement %s", (value) => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    const file = "crates/katana-render-runtime/Cargo.toml";
    const original = actual.files.get(file) ?? "";
    const changed = original.replace(
      /^(katana-render-html = ")(\d+\.\d+\.\d+)"/m,
      (_match, key: string, version: string) => `${key}${value === "=" ? `=${version}` : value}"`,
    );
    expect(changed).not.toBe(original);
    actual.files.set(file, changed);
    expect(actual.inspect()).toContain("!unresolved-executable");
    expect(actual.records).toEqual([]);
  });

  test.each(nativeConsumerMutations)("native consumer rejects %j", (mutation) => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    if (mutation.needle) expect(actual.source).toContain(mutation.needle);
    const changed = mutation.needle
      ? actual.source.replace(mutation.needle, mutation.replacement)
      : actual.source + mutation.replacement;
    expect(actual.inspect(changed, mutation.caller)).toContain("!unresolved-executable");
    expect(actual.records).toEqual([]);
  });

  test.each([
    [
      "binary argv",
      '[binary, "writes_fixture_feature_state_interactive"',
      '[fixture, "writes_fixture_feature_state_interactive"',
    ],
    ["environment source", "...process.env", "...process.argv"],
    ["nonce binding", "KRR_HTML_FEATURE_NONCE: nonce", "KRR_HTML_FEATURE_NONCE: binarySha256"],
    [
      "binary hash binding",
      "KRR_HTML_FEATURE_BINARY_SHA256: binarySha256",
      "KRR_HTML_FEATURE_BINARY_SHA256: sourceSha256",
    ],
    [
      "catalog operation JSON binding",
      "KRR_HTML_FEATURE_OPERATION_JSON: JSON.stringify(operation)",
      "KRR_HTML_FEATURE_OPERATION_JSON: JSON.stringify(request)",
    ],
    ["function moved", "function captureKrrCatalogCondition(", "function movedCatalogCondition("],
  ])("dynamic native consumer rejects changed %s binding", (_name, needle, replacement) => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    expect(actual.source).toContain(needle);
    expect(actual.inspect(actual.source.replace(needle, replacement))).toContain(
      "!unresolved-executable",
    );
    expect(actual.records).toEqual([]);
  });

  test("dynamic native consumer rejects a missing named spawn", () => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    const call = "Bun.spawnSync";
    const offset = actual.source.lastIndexOf(call);
    expect(offset).toBeGreaterThan(0);
    const changed = [
      actual.source.slice(0, offset),
      "JSON.stringify",
      actual.source.slice(offset + call.length),
    ].join("");
    expect(actual.inspect(changed)).toContain("!unresolved-executable");
    expect(actual.records).toEqual([]);
  });

  test("dynamic native consumer rejects a wrong catalog selector", () => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    const selector = "writes_fixture_feature_state_interactive";
    const offset = actual.source.lastIndexOf(selector);
    expect(offset).toBeGreaterThan(0);
    const changed =
      actual.source.slice(0, offset) +
      "unverified_catalog_test" +
      actual.source.slice(offset + selector.length);
    expect(actual.inspect(changed)).toContain("!unresolved-executable");
    expect(actual.records).toEqual([]);
  });

  test.each([
    ["options head", "options.binary,", "options.other,"],
    ["unknown flag", '"--width",', '"--hidden",'],
    ["unbound viewport", "String(viewport.width)", "String(other.width)"],
    [
      "unknown tail",
      '...scrolls.flatMap(({ requested }) => ["--scroll-y", String(requested)])',
      "...unbound",
    ],
    ["wrong scroll flag", '"--scroll-y", String(requested)', '"--hidden", String(requested)'],
    ["unknown scroll data", "String(requested)", "String(unbound)"],
  ])("native fidelity argv rejects %s", (_name, needle, replacement) => {
    const actual = nativeHtmlSourceFixture("scripts/html/fidelity-suite.ts");
    expect(actual.source).toContain(needle);
    expect(actual.inspect(actual.source.replace(needle, replacement))).toContain(
      "!unresolved-executable",
    );
    expect(actual.records).toEqual([]);
  });

  test.each([
    ["owner proof missing", "docs/release/module-proofs.json", undefined],
    [
      "wrong published owner",
      "docs/release/module-proofs.json",
      '{"crates":{"katana-render-html":{"version":"0.0.0","checksum":"other"}}}',
    ],
    ["member missing", "Cargo.toml", ""],
    ["unknown package", "crates/katana-render-runtime/Cargo.toml", '[package]\nname="other"'],
    [
      "wrong lib",
      "crates/katana-render-runtime/Cargo.toml",
      '[package]\nname="katana-render-runtime"\n[lib]\npath="src/other.rs"',
    ],
    ["entrypoint missing", "crates/katana-render-runtime/src/lib.rs", undefined],
    ["producer missing", "scripts/release/html_diagnostic_sources.py", undefined],
  ])("native Cargo registration rejects %s", (_name, path, text) => {
    const actual = nativeHtmlSourceFixture("scripts/html/dynamic-fidelity.ts");
    if (text === undefined) actual.files.delete(path);
    else actual.files.set(path, text);
    expect(actual.inspect()).toContain("!unresolved-executable");
    expect(actual.records).toEqual([]);
  });
}
