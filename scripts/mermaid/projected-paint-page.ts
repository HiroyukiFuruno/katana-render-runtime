import type {
  PaintElementSnapshot,
  PaintProjectionPageRequest,
  PaintProjectionPageResult,
} from "./paint-operation-contract";

export function paintProjectionPageOperation(
  request: PaintProjectionPageRequest,
): PaintProjectionPageResult {
  const svg = document.querySelector<SVGSVGElement>("#diagram svg");
  if (svg === null) throw new Error("Paint projection SVG is missing");
  assertSupportedSvg(svg);
  const elements = svgElements(svg);
  if (request.operation === "capture") {
    return {
      elements: elements.map((element) => paintSnapshot(element)),
      visibility: visibilitySignature(elements),
    };
  }
  assertSameInventory(elements, request.candidate.elements);
  const idMap = buildIdMap(request.candidate.elements, elements);
  for (const [index, element] of elements.entries()) {
    const snapshot = request.candidate.elements[index];
    if (snapshot === undefined || snapshot.localName !== element.localName) {
      throw new Error("Paint projection source element order differs");
    }
    applyStyle(element, snapshot, idMap);
  }
  const paintVisibility = visibilitySignature(elements);
  if (paintVisibility !== request.candidate.visibility) {
    throw new Error("Paint projection changed computed visibility or alpha");
  }
  return { svg: svg.outerHTML, graphicsElementCount: elements.length, paintVisibility };

  function assertSupportedSvg(root: SVGSVGElement) {
    if (root.querySelector("image,foreignObject") !== null) {
      throw new Error("Paint projection does not support image or foreignObject content");
    }
  }

  function paintSnapshot(element: SVGElement): PaintElementSnapshot {
    const style = getComputedStyle(element);
    return {
      localName: element.localName,
      id: element.getAttribute("id") ?? "",
      fill: style.fill,
      stroke: style.stroke,
      color: style.color,
      stopColor: style.stopColor,
      floodColor: style.floodColor,
      lightingColor: style.lightingColor,
    };
  }

  function assertSameInventory(target: SVGElement[], source: PaintElementSnapshot[]) {
    if (target.length !== source.length) {
      throw new Error("Paint projection source element inventories differ");
    }
  }

  function visibilitySignature(items: SVGElement[]): string {
    return JSON.stringify(items.map((element) => visibilityRecord(element)));
  }

  function visibilityRecord(element: SVGElement): unknown[] {
    const style = getComputedStyle(element);
    return [
      element.localName,
      style.opacity,
      style.fillOpacity,
      style.strokeOpacity,
      style.display,
      style.visibility,
      paintAlpha(element, style.fill),
      paintAlpha(element, style.stroke),
      element.localName === "stop" ? colorAlpha(style.stopColor) : "",
      element.localName === "stop" ? style.stopOpacity : "",
    ];
  }

  function paintAlpha(element: SVGElement, value: string): string {
    if (value.trim().toLowerCase() === "none") return "none";
    const id = paintReferenceId(value);
    return id === null ? `solid/${colorAlpha(value)}` : gradientAlpha(element, id);
  }

  function paintReferenceId(value: string): string | null {
    if (!value.trim().toLowerCase().startsWith("url(")) return null;
    const match = value.trim().match(/^url\(["']?#([^"')]+)["']?\)$/);
    if (match === null || match[1] === undefined) {
      throw new Error(`Paint projection requires a local reference: ${value}`);
    }
    return match[1];
  }

  function gradientAlpha(element: SVGElement, id: string): string {
    const svgRoot = element.ownerSVGElement ?? (element instanceof SVGSVGElement ? element : null);
    if (svgRoot === null) throw new Error("Paint projection URL is invalid");
    const gradient = Array.from(
      svgRoot.querySelectorAll<SVGGradientElement>("linearGradient,radialGradient"),
    ).find((item) => item.id === id);
    if (gradient === undefined) throw new Error(`Paint projection reference is unresolved: ${id}`);
    const stops = Array.from(gradient.querySelectorAll<SVGStopElement>("stop"));
    if (stops.length === 0) throw new Error(`Paint projection gradient has no stops: ${id}`);
    return `gradient/${JSON.stringify(
      stops.map((stop) => {
        const style = getComputedStyle(stop);
        return [stop.getAttribute("offset") ?? "0", colorAlpha(style.stopColor), style.stopOpacity];
      }),
    )}`;
  }

  function colorAlpha(value: string): string {
    const normalized = value.trim().toLowerCase();
    if (normalized === "transparent") return "0";
    const match = normalized.match(/^rgba?\((.*)\)$/);
    if (match === null) throw new Error(`Paint projection color is unsupported: ${value}`);
    return alphaFromColorBody(match[1] ?? "", value);
  }

  function alphaFromColorBody(body: string, value: string): string {
    const parts = body.includes(",")
        ? body.split(",").map((part) => part.trim())
        : body.replace("/", " ").trim().split(/\s+/),
      alphaText = parts[3] ?? "1",
      alpha = Number.parseFloat(alphaText.replace(/%$/, ""));
    if ((parts.length !== 3 && parts.length !== 4) || !Number.isFinite(alpha)) {
      throw new Error(`Paint projection color alpha is invalid: ${value}`);
    }
    return String(Math.min(1, Math.max(0, alphaText.endsWith("%") ? alpha / 100 : alpha)));
  }

  function svgElements(root: SVGSVGElement): SVGElement[] {
    return [root, ...Array.from(root.querySelectorAll<SVGElement>("*"))];
  }

  function buildIdMap(source: PaintElementSnapshot[], target: SVGElement[]): Map<string, string> {
    const result = new Map<string, string>(),
      targetToSource = new Map<string, string>();
    for (const [index, sourceElement] of source.entries()) {
      if (sourceElement.id === "") continue;
      recordIdMapping(sourceElement.id, target[index]?.getAttribute("id"));
    }
    return result;

    function recordIdMapping(sourceId: string, targetId: string | null | undefined): void {
      if (targetId === null || targetId === undefined || targetId === "") {
        throw new Error("Paint projection cannot map an SVG reference ID");
      }
      const mappedTarget = result.get(sourceId),
        mappedSource = targetToSource.get(targetId);
      if (mappedTarget !== undefined && mappedTarget !== targetId) {
        throw new Error("Paint projection cannot map an SVG reference ID");
      }
      if (mappedSource !== undefined && mappedSource !== sourceId) {
        throw new Error("Paint projection cannot map an SVG reference ID");
      }
      if (mappedTarget !== undefined) return;
      targetToSource.set(targetId, sourceId);
      result.set(sourceId, targetId);
    }
  }

  function applyStyle(
    element: SVGElement,
    snapshot: PaintElementSnapshot,
    idMap: Map<string, string>,
  ) {
    const properties = [
      ["fill", snapshot.fill],
      ["stroke", snapshot.stroke],
      ["color", snapshot.color],
      ["stop-color", snapshot.stopColor],
      ["flood-color", snapshot.floodColor],
      ["lighting-color", snapshot.lightingColor],
    ] as const;
    for (const [property, value] of properties) {
      if (value.trim() === "") throw new Error(`Paint projection ${property} is unavailable`);
      element.style.setProperty(property, remapReference(value, idMap), "important");
    }
  }

  function remapReference(value: string, idMap: Map<string, string>): string {
    const trimmed = value.trim();
    if (!trimmed.toLowerCase().startsWith("url(")) return trimmed;
    const match = trimmed.match(/^url\(["']?#([^"')]+)["']?\)$/);
    if (match === null) throw new Error(`Paint projection requires a local reference: ${value}`);
    const id = match[1],
      targetId = id === undefined ? undefined : idMap.get(id);
    if (targetId === undefined)
      throw new Error(`Paint projection reference is unresolved: ${value}`);
    return `url(#${targetId})`;
  }
}
