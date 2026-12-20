export const strictBoundaryMutations = [
  {
    kind: "missing callback",
    pathIndex: 4,
    change: (code: string) => code.replace("page.evaluate", "page.other"),
    error: "callback inventory/order changed",
  },
  {
    kind: "computed callback",
    pathIndex: 4,
    change: (code: string) => code.replace("page.evaluate", 'page["evaluate"]'),
    error: "computed official strict page API",
  },
  {
    kind: "strict viewport capability check removed",
    pathIndex: 2,
    change: (code: string) => code.replace("if (page.setViewportSize === undefined)", "if (false)"),
    error: "changed/missing shared SVG consumer",
  },
  {
    kind: "strict viewport resize removed",
    pathIndex: 2,
    change: (code: string) => code.replace("  await page.setViewportSize(viewport);\n", ""),
    error: "changed/missing shared SVG consumer",
  },
  {
    kind: "strict viewport callback changed",
    pathIndex: 2,
    change: (code: string) =>
      code.replace("page.evaluate(sizeSvgCapture, {", "page.evaluate(otherCapture, {"),
    error: "changed/missing shared SVG consumer",
  },
  {
    kind: "extra global callback",
    pathIndex: 4,
    change: (code: string) => `${code}\npage.evaluate(() => document.title);`,
    error: "callback inventory/order changed",
  },
  {
    kind: "escaped callback",
    pathIndex: 4,
    change: (code: string) =>
      code.replace(
        "const references = await page.evaluate(() => {",
        "const escaped = page.evaluate; const references = await escaped(() => {",
      ),
    error: "escaped official strict page.evaluate API",
  },
  {
    kind: "helper branch",
    pathIndex: 4,
    change: (code: string) =>
      code.replace("if (!image.complete || decoding)", "if (image.complete || decoding)"),
    error: "helper call/branch changed",
  },
  {
    kind: "image callback order",
    pathIndex: 4,
    change: (code: string) =>
      code.replace(
        "const urls = strictSvgExternalImageUrls(references);",
        "page.evaluate(() => document.title); const urls = strictSvgExternalImageUrls(references);",
      ),
    error: "callback inventory/order changed",
  },
  {
    kind: "page shadow",
    pathIndex: 4,
    change: (code: string) =>
      code.replace("  const references =", "  const page = null; const references ="),
    error: "page callback parameter shadow/reassignment",
  },
  {
    kind: "page reassignment",
    pathIndex: 4,
    change: (code: string) =>
      code.replace("  const references =", "  page = page; const references ="),
    error: "page callback parameter shadow/reassignment",
  },
  {
    kind: "page alias",
    pathIndex: 4,
    change: (code: string) =>
      code.replace(
        "  const references = await page.evaluate",
        "  const receiver = page; const references = await receiver.evaluate",
      ),
    error: "callback inventory/order changed",
  },
  {
    kind: "strict caller branch",
    pathIndex: 0,
    change: (code: string) =>
      code.replace(
        "if (strict) {\n      const capturePage",
        "if (!strict) {\n      const capturePage",
      ),
    error: "caller call/branch changed",
  },
  {
    kind: "strict caller helper",
    pathIndex: 0,
    change: (code: string) =>
      code.replace(
        "const loadedSvg = await assignStrictSvg(capturePage, primarySvg)",
        "const loadedSvg = await observeCaptureSnapshot(capturePage)",
      ),
    error: "caller call/branch changed",
  },
  {
    kind: "strict asset loading",
    pathIndex: 0,
    change: (code: string) =>
      code.replace("path: this.options.mermaidJs", "path: this.options.mermaidZenumlJs"),
    error: "caller call/branch changed",
  },
  {
    kind: "raster snapshot caller",
    pathIndex: 1,
    change: (code: string) =>
      code.replace(
        "strict ? await observeCaptureSnapshot(page) : null",
        "!strict ? await observeCaptureSnapshot(page) : null",
      ),
    error: "caller call/branch changed",
  },
  {
    kind: "global helper reassignment",
    pathIndex: 0,
    change: (code: string) => `${code}\nassignStrictSvg = null;`,
    error: "owned source pin changed",
  },
  {
    kind: "caller import alias",
    pathIndex: 0,
    change: (code: string) =>
      code.replace("  assignStrictSvg,", "  assignStrictSvg as hiddenAssign,"),
    error: "owned source pin changed",
  },
  {
    kind: "source parser position drift",
    pathIndex: 4,
    change: (code: string) => `// shifted physical parser positions\n${code}`,
    error: "parser source position changed",
  },
] as const;
