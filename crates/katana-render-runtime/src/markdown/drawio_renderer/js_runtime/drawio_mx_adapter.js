function katanaInstallDrawioMxUtils(context) {
  if (typeof mxUtils !== "object") {
    return;
  }
  mxUtils.createXmlDocument = katanaDrawioCreateXmlDocument;
  mxUtils.isValidColor = (value) =>
    typeof globalThis.__katanaIsValidCssColor === "function" &&
    globalThis.__katanaIsValidCssColor(value);
  mxUtils.load = (url) =>
    katanaDrawioResourceResponse(context.resources, context.externalResources, url);
  mxUtils.get = (url, onload, onerror) =>
    katanaDrawioGetResource(context.resources, context.externalResources, url, onload, onerror);
}

function katanaDrawioGetResource(resources, externalResources, url, onload, onerror) {
  const response = katanaDrawioResourceResponse(resources, externalResources, url);
  katanaDispatchDrawioResourceResponse(response, onload, onerror);
  return response;
}

function katanaDispatchDrawioResourceResponse(response, onload, onerror) {
  if (katanaDrawioIsOkResponse(response)) {
    onload?.(response);
    return;
  }
  onerror?.(response);
}

function katanaDrawioIsOkResponse(response) {
  return [response.getStatus() >= 200, response.getStatus() < 300].every(Boolean);
}

function katanaInstallDrawioImageBundles(context) {
  if (typeof mxGraph !== "function") {
    return;
  }
  const originalGetImageFromBundles = mxGraph.prototype.getImageFromBundles;
  mxGraph.prototype.getImageFromBundles = function getImageFromBundles(key, ...args) {
    return katanaDrawioImageFromBundles(
      context.resources,
      context.externalResources,
      originalGetImageFromBundles,
      this,
      key,
      args,
    );
  };
}

function katanaDrawioImageFromBundles(
  resources,
  externalResources,
  originalGetImageFromBundles,
  graph,
  key,
  args,
) {
  const resource = katanaDrawioResourceForUrl(resources, externalResources, key);
  if (katanaIsDrawioSvgResource(resource)) {
    return katanaDrawioDataUri(resource);
  }
  return katanaDrawioBundleFallback(originalGetImageFromBundles, graph, key, args);
}

function katanaIsDrawioSvgResource(resource) {
  return resource?.mime_type === "image/svg+xml";
}

function katanaDrawioBundleFallback(originalGetImageFromBundles, graph, key, args) {
  if (typeof originalGetImageFromBundles === "function") {
    return originalGetImageFromBundles.apply(graph, [key, ...args]);
  }
  return key;
}

function katanaInstallDrawioSvgImages(context) {
  if (typeof mxSvgCanvas2D !== "function") {
    return;
  }
  const originalImage = mxSvgCanvas2D.prototype.image;
  mxSvgCanvas2D.prototype.image = function image(x, y, width, height, src, aspect, flipH, flipV) {
    originalImage.call(
      this,
      x,
      y,
      width,
      height,
      katanaDrawioResolvedImageSrc(context.resources, context.externalResources, src),
      aspect,
      flipH,
      flipV,
    );
  };
}

function katanaDrawioResolvedImageSrc(resources, externalResources, src) {
  const resource = katanaDrawioResourceForUrl(resources, externalResources, src);
  return [katanaDrawioImageResourceSrc(resource), src].filter(Boolean)[0];
}

function katanaResolveDrawioHtmlImages(svg, context) {
  for (const image of Array.from(svg.querySelectorAll("img"))) {
    const src = image.getAttribute("src");
    if (!src) continue;
    image.setAttribute(
      "src",
      katanaDrawioResolvedImageSrc(context.resources, context.externalResources, src),
    );
  }
}

function katanaDrawioResourceForUrl(resources, externalResources, url) {
  const path = katanaDrawioResourcePath(url);
  if (katanaIsExternalIconfinderUrl(url) && !externalResources.has(path)) {
    return undefined;
  }
  return resources.get(path);
}

function katanaDrawioImageResourceSrc(resource) {
  return [resource].filter(Boolean).map(katanaDrawioDataUri).concat([""])[0];
}

function katanaDrawioDataUri(resource) {
  return `data:${resource.mime_type};base64,${katanaDrawioResourceBase64(resource)}`;
}

function katanaInstallDrawioOwnerSvgElement() {
  if (!katanaNeedsDrawioOwnerSvgElement()) {
    return;
  }
  Object.defineProperty(KatanaNode.prototype, "ownerSVGElement", {
    get() {
      return katanaOwnerSvgElement(this);
    },
  });
}

function katanaNeedsDrawioOwnerSvgElement() {
  return [
    typeof KatanaNode === "function",
    !Object.getOwnPropertyDescriptor(KatanaNode.prototype, "ownerSVGElement"),
  ].every(Boolean);
}

function katanaOwnerSvgElement(node) {
  const state = { node, result: null };
  while (katanaShouldContinueOwnerSvgSearch(state)) {
    katanaSearchOwnerSvgStep(state);
  }
  return state.result;
}

function katanaShouldContinueOwnerSvgSearch(state) {
  return [state.node !== null, state.result === null].every(Boolean);
}

function katanaSearchOwnerSvgStep(state) {
  if (String(state.node.nodeName).toLowerCase() === "svg") {
    state.result = state.node;
    return;
  }
  state.node = state.node.parentNode;
}
