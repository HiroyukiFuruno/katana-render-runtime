import type { PageHandle } from "./official-renderer-types";

export async function neutralizePagePaint(page: PageHandle) {
  return page.evaluate(() => {
    const gradientColors = new Map<string, "black" | "white">();

    function assertSupportedNeutralSvg(svg: SVGSVGElement) {
      if (svg.querySelector("image, foreignObject") !== null) {
        throw new Error("Neutral paint does not support image or foreignObject content");
      }
    }

    function neutralColor(value: string, color: "black" | "white"): string {
      const normalized = value.trim().toLowerCase();
      if (normalized === "none") return "none";
      const channel = color === "black" ? 0 : 255;
      return `rgb(${channel} ${channel} ${channel} / ${computedColorAlpha(normalized, value)})`;
    }

    function computedColorAlpha(normalized: string, original: string): number {
      const match = normalized.match(/^rgba?\((.*)\)$/);
      if (match === null)
        throw new Error(`Neutral paint does not support computed color: ${original}`);
      const body = match[1] ?? "";
      const parts = body.includes(",")
        ? body.split(",").map((part) => part.trim())
        : body.replace("/", " ").trim().split(/\s+/);
      return alphaFromColorParts(parts, original);
    }

    function alphaFromColorParts(parts: string[], original: string): number {
      if (parts.length !== 3 && parts.length !== 4) {
        throw new Error(`Neutral paint computed color has invalid channels: ${original}`);
      }
      const alphaText = parts[3] ?? "1";
      const alpha = Number.parseFloat(alphaText.replace(/%$/, ""));
      if (!Number.isFinite(alpha))
        throw new Error(`Neutral paint computed alpha is invalid: ${original}`);
      return Math.min(1, Math.max(0, alphaText.endsWith("%") ? alpha / 100 : alpha));
    }

    function neutralizeElementPaint(element: SVGElement) {
      const style = getComputedStyle(element),
        isText = ["text", "tspan", "textPath"].includes(element.localName),
        fill = neutralizePaint(element, style.fill, isText ? "black" : "white"),
        stroke = neutralizePaint(element, style.stroke, "black");
      element.style.setProperty("fill", fill, "important");
      element.style.setProperty("stroke", stroke, "important");
    }

    function paintVisibilitySignature(svg: SVGSVGElement, graphics: SVGElement[]): string {
      const graphicSet = new Set<Element>(graphics);
      const elements: Element[] = [svg, ...Array.from(svg.querySelectorAll("*"))];
      return JSON.stringify(
        elements.map((element) => {
          const style = getComputedStyle(element);
          const record: Record<string, string | boolean> = {
            name: element.localName,
            graphic: graphicSet.has(element),
            opacity: style.opacity,
            fillOpacity: style.fillOpacity,
            strokeOpacity: style.strokeOpacity,
            display: style.display,
            visibility: style.visibility,
          };
          if (graphicSet.has(element)) {
            record.fill = paintAlphaSignature(element as SVGElement, style.fill);
            record.stroke = paintAlphaSignature(element as SVGElement, style.stroke);
          }
          if (element.localName === "stop") {
            record.stopColor = computedColorAlphaSignature(style.stopColor);
            record.stopOpacity = style.stopOpacity;
          }
          return record;
        }),
      );
    }

    function paintAlphaSignature(element: SVGElement, value: string): string {
      if (value.trim().toLowerCase() === "none") return "none";
      const gradientId = gradientReference(value);
      if (gradientId === null) return `solid/${computedColorAlphaSignature(value)}`;
      const svg = element.ownerSVGElement;
      if (svg === null) throw new Error("Paint reference is outside its SVG root");
      const gradient = Array.from(
        svg.querySelectorAll<SVGLinearGradientElement | SVGRadialGradientElement>(
          "linearGradient,radialGradient",
        ),
      ).find((item) => item.getAttribute("id") === gradientId);
      if (gradient === undefined) throw new Error(`Paint reference is unresolved: ${gradientId}`);
      const stops = Array.from(gradient.querySelectorAll<SVGStopElement>("stop"));
      if (stops.length === 0) throw new Error(`Paint gradient has no stops: ${gradientId}`);
      return `gradient/${JSON.stringify(
        stops.map((stop) => {
          const style = getComputedStyle(stop);
          return [
            stop.getAttribute("offset") ?? "0",
            computedColorAlphaSignature(style.stopColor),
            style.stopOpacity,
          ];
        }),
      )}`;
    }

    function computedColorAlphaSignature(value: string): string {
      const normalized = value.trim().toLowerCase();
      if (normalized === "transparent") return "0";
      const match = normalized.match(/^rgba?\((.*)\)$/);
      if (match === null)
        throw new Error(`Paint visibility has unsupported computed color: ${value}`);
      const body = match[1] ?? "";
      const parts = body.includes(",")
        ? body.split(",").map((part) => part.trim())
        : body.replace("/", " ").trim().split(/\s+/);
      return String(alphaFromColorParts(parts, value));
    }

    function neutralizePaint(element: SVGElement, value: string, color: "black" | "white"): string {
      const gradientId = gradientReference(value);
      if (gradientId !== null) {
        registerGradientColor(element.ownerSVGElement, gradientId, color);
        return value;
      }
      return neutralColor(value, color);
    }

    function gradientReference(value: string): string | null {
      const normalized = value.trim();
      if (!normalized.toLowerCase().startsWith("url(")) return null;
      const match = normalized.match(/^url\(["']?#([^"')]+)["']?\)$/);
      if (match === null) throw new Error(`Neutral paint requires a local SVG gradient: ${value}`);
      return match[1] ?? null;
    }

    function registerGradientColor(
      svg: SVGSVGElement | null,
      gradientId: string,
      color: "black" | "white",
    ) {
      if (svg === null) throw new Error("Neutral paint element is outside its SVG root");
      const gradients = Array.from(svg.querySelectorAll("linearGradient,radialGradient"));
      const gradient = gradients.find((item) => item.getAttribute("id") === gradientId);
      if (gradient === undefined || gradient.querySelectorAll("stop").length === 0) {
        throw new Error(`Neutral paint gradient is missing local stops: ${gradientId}`);
      }
      const existing = gradientColors.get(gradientId);
      if (existing !== undefined && existing !== color) {
        throw new Error(
          `Neutral paint gradient has conflicting fill and stroke uses: ${gradientId}`,
        );
      }
      gradientColors.set(gradientId, color);
    }

    function neutralizeGradientStops(svg: SVGSVGElement) {
      for (const [gradientId, color] of gradientColors) {
        const gradient = Array.from(svg.querySelectorAll("linearGradient,radialGradient")).find(
          (item) => item.getAttribute("id") === gradientId,
        );
        if (gradient === undefined)
          throw new Error(`Neutral paint gradient disappeared: ${gradientId}`);
        for (const stop of Array.from(gradient.querySelectorAll("stop"))) {
          stop.style.setProperty(
            "stop-color",
            neutralColor(getComputedStyle(stop).stopColor, color),
            "important",
          );
        }
      }
    }

    const svg = document.querySelector<SVGSVGElement>("#diagram svg");
    if (svg === null) throw new Error("Neutral paint source SVG is missing");
    assertSupportedNeutralSvg(svg);
    const selector = "path,rect,circle,ellipse,line,polyline,polygon,text,tspan,textPath,use";
    const graphics = Array.from(svg.querySelectorAll(selector));
    if (graphics.length === 0) throw new Error("Neutral paint has no supported graphics elements");
    const paintVisibility = paintVisibilitySignature(svg, graphics as SVGElement[]);
    for (const element of graphics) neutralizeElementPaint(element as SVGElement);
    neutralizeGradientStops(svg);
    const capture = document.querySelector<HTMLElement>("#capture");
    if (capture === null) throw new Error("Neutral paint capture canvas is missing");
    capture.style.backgroundColor = "#ffffff";
    return { svg: svg.outerHTML, graphicsElementCount: graphics.length, paintVisibility };
  });
}
