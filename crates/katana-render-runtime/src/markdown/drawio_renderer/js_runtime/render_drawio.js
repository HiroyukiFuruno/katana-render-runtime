function katanaRenderDrawioSvg() {
  const request = katanaDrawioRenderRequest();
  const container = katanaCreateDrawioViewerContainer(request.source);
  const viewer = katanaCreateDrawioViewer(container);
  return katanaViewerSvgMarkup(viewer);
}

function katanaDrawioRenderRequest() {
  const request = globalThis.__katanaDrawioRequest;
  katanaAssertDrawioRequest(request);
  katanaAssertDrawioViewerRuntime();
  return request;
}

function katanaAssertDrawioRequest(request) {
  if (!request?.source) {
    throw new Error("Draw.io render request is missing");
  }
}

function katanaAssertDrawioViewerRuntime() {
  if (typeof GraphViewer !== "function") {
    throw new Error("Draw.io viewer runtime is not initialized");
  }
}

function katanaCreateDrawioViewerContainer(source) {
  const container = document.createElement("div");
  container.setAttribute("id", "graph-container");
  container.setAttribute("class", "mxgraph");
  container.setAttribute("data-mxgraph", JSON.stringify(katanaDrawioViewerConfig(source)));
  document.body.appendChild(container);
  return container;
}

function katanaDrawioViewerConfig(source) {
  return {
    xml: katanaDrawioSourceForViewer(source),
    toolbar: "",
    "auto-fit": false,
    "auto-crop": false,
    "auto-origin": true,
    "check-visible-state": false,
  };
}

function katanaDrawioSourceForViewer(source) {
  const xml = String(source)
    .trim()
    .replace(/^<\?xml[^>]*>\s*/i, "");
  return katanaDrawioUncompressedModel(xml) ?? xml;
}

function katanaDrawioUncompressedModel(xml) {
  if (/<mxfile(?:\s|>)/i.test(xml) && xml.includes("data:page/id,")) {
    return null;
  }
  return katanaDrawioFirstUncompressedModel(xml);
}

function katanaDrawioFirstUncompressedModel(xml) {
  const start = xml.indexOf("<mxGraphModel");
  const end = xml.indexOf("</mxGraphModel>");
  if (katanaHasDrawioModelRange(start, end)) {
    return xml.slice(start, end + "</mxGraphModel>".length);
  }
  return null;
}

function katanaHasDrawioModelRange(start, end) {
  return [start >= 0, end >= start].every(Boolean);
}

function katanaCreateDrawioViewer(container) {
  const state = { viewer: null };
  GraphViewer.createViewerForElement(container, (viewer) => {
    state.viewer = viewer;
  });
  return katanaRequiredDrawioViewer(state, container);
}

function katanaRequiredDrawioViewer(state, container) {
  if (state.viewer?.graph) {
    return state.viewer;
  }
  throw new Error(katanaDrawioViewerError(container));
}

function katanaDrawioViewerError(container) {
  const message = katanaInnerText(container) || "Draw.io viewer did not produce SVG";
  return `Draw.io viewer failed: ${message}`;
}

function katanaViewerSvgMarkup(viewer) {
  katanaClearResolvedPageBackgroundSource(viewer.graph);
  const svg = viewer.graph.getSvg();
  katanaMaterializeLinkedPageImages(svg, viewer);
  katanaConfigureDrawioSvg(svg);
  katanaPostprocessDrawioSvg(svg);
  katanaResolveDrawioHtmlImages(svg, KATANA_DRAWIO_RUNTIME_CONTEXT);
  return new XMLSerializer().serializeToString(svg);
}

function katanaClearResolvedPageBackgroundSource(graph) {
  const background = graph.backgroundImage;
  if (
    background?.originalSrc?.startsWith("data:page/id,") &&
    background.src?.startsWith("data:image/svg+xml")
  ) {
    background.src = katanaNormalizeLinkedPageSvgDataUri(background.src);
    background.originalSrc = undefined;
  }
}

function katanaNormalizeLinkedPageSvgDataUri(source) {
  const prefix = "data:image/svg+xml;base64,";
  if (!source?.startsWith(prefix)) {
    return source;
  }
  const encoded = source.slice(prefix.length);
  let markup;
  try {
    markup = decodeURIComponent(escape(atob(encoded)));
  } catch (_error) {
    return source;
  }
  if (!/^<svg\b/.test(markup)) {
    return source;
  }
  const normalizedMarkup = /^<svg\b[^>]*\bxmlns\s*=/.test(markup)
    ? markup
    : markup.replace(/^<svg\b/, '<svg xmlns="http://www.w3.org/2000/svg"');
  const document = new DOMParser().parseFromString(normalizedMarkup, "image/svg+xml");
  const root = document.documentElement;
  if (root?.localName !== "svg") throw new Error("Invalid linked Draw.io page SVG");
  // WHY: 独立した背景ページに親のテーマを適用しない。
  [root, ...root.querySelectorAll("*")].forEach(katanaResolveIndependentPagePaint);
  const serialized = new XMLSerializer().serializeToString(root);
  return `${prefix}${btoa(unescape(encodeURIComponent(serialized)))}`;
}

function katanaResolveIndependentPagePaint(element) {
  const style = element.getAttribute("style");
  if (!style) return;
  const resolved = style
    .replace(KATANA_DRAWIO_LIGHT_DARK_PATTERN, (_match, light) => light)
    .replace(/var\(--ge-adaptive-(?:fg|bg),\s*([^()]+)\)/gi, (_match, fallback) => fallback);
  if (resolved === style) return;
  element.setAttribute("style", resolved);
  katanaApplyDrawioStyleColorAttributes(element, resolved);
}

function katanaMaterializeLinkedPageImages(svg, viewer) {
  for (const image of Array.from(svg.querySelectorAll("image"))) {
    const href =
      image.getAttribute("href") ||
      image.getAttributeNS("http://www.w3.org/1999/xlink", "href") ||
      image.getAttribute("xlink:href");
    if (!href?.startsWith("data:page/id,")) {
      continue;
    }
    const pageId = href.slice("data:page/id,".length);
    const pageIndex = viewer.getIndexById(pageId);
    if (pageIndex < 0 || !viewer.diagrams[pageIndex]) {
      throw new Error(`Draw.io linked page was not found: ${pageId}`);
    }
    const linkedImage = viewer.getImageForGraphModel(
      Editor.parseDiagramNode(viewer.diagrams[pageIndex]),
    );
    const source = katanaNormalizeLinkedPageSvgDataUri(linkedImage.src);
    image.setAttribute("href", source);
    image.setAttributeNS("http://www.w3.org/1999/xlink", "xlink:href", source);
  }
}

function katanaConfigureDrawioSvg(svg) {
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-roledescription", "drawio");
}

katanaRenderDrawioSvg();
