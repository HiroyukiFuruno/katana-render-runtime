import { createHash } from "node:crypto";
import { parseSync } from "@swc/core";
import { astObject, browserAstNodes } from "./runtime-unused-origin";
import { strictCaptureSource } from "./strict-page-contract";
import { strictPageApi, strictPageMember, strictPageUse } from "./strict-page-selectors";

export function strictSemanticSha256(node: Record<string, unknown>) {
  return createHash("sha256")
    .update(
      JSON.stringify(node, (key, value: unknown) =>
        ["span", "ctxt", "raw"].includes(key)
          ? undefined
          : key === "spread" && value !== null
            ? true
            : value,
      ),
    )
    .digest("hex");
}

export function strictHelperInventory(sourcePath: string, code: string) {
  const module = parseSync(code, { syntax: "typescript" });
  if (module.span.start !== 1)
    throw new Error(`official strict parser source position changed: ${sourcePath}`);
  const expected =
    sourcePath === strictCaptureSource
      ? [
          "resizeSvgCapture.evaluate",
          "prepareStrictSvgCapture.setViewportSize.read",
          "prepareStrictSvgCapture.evaluate",
          "prepareStrictSvgCapture.setViewportSize.call",
          "assignStrictSvg.evaluate",
          "observeCaptureSnapshot.evaluate",
        ]
      : ["waitForStrictSvgExternalImages.evaluate", "waitForStrictSvgExternalImages.evaluate"];
  const found: {
    method: string;
    api: string;
    use: "call" | "read";
    node: Record<string, unknown>;
    owner: Record<string, unknown>;
  }[] = [];
  for (const entry of module.body) {
    if (entry.type !== "ExportDeclaration" || entry.declaration.type !== "FunctionDeclaration")
      continue;
    const owner = astObject.parse(entry.declaration);
    const method = entry.declaration.identifier?.value ?? "";
    for (const { node } of browserAstNodes(owner, method, owner).filter(strictPageMember)) {
      if (astObject.parse(node.property).type === "Computed")
        throw new Error("computed official strict page API");
      found.push({
        method,
        api: strictPageApi(node),
        use: strictPageUse(owner, node),
        node,
        owner,
      });
    }
  }
  const allMembers = browserAstNodes(module).filter(strictPageMember);
  if (
    found.map(({ method, api, use }) => `${method}.${api}.${use}`).join("/") !==
      expected.map((entry) => (entry.endsWith(".evaluate") ? `${entry}.call` : entry)).join("/") ||
    allMembers.length !== expected.length
  )
    throw new Error(`official strict callback inventory/order changed: ${sourcePath}`);
  return { module, found };
}
