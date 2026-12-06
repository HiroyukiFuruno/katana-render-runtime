function katanaDrawioRichLabelClientBox(context) {
  const root = katanaDrawioRichLabelMeasureNode(context.node);
  if (!root) return null;
  const css = katanaCssText(root);
  const inherited = katanaTextFontContext(root).inherited;
  const strut = katanaDrawioRichLabelStrut(root);
  if (!Number.isFinite(strut)) return null;
  const lines = [{ runs: [], height: strut }];
  katanaDrawioRichLabelVisit(root, inherited, css, lines, strut);
  const measured = lines.map((line) => katanaDrawioRichLabelMeasureLine(line));
  if (measured.some((line) => line === null)) return null;
  const height = measured.reduce((total, line) => total + line.height, 0);
  if (!Number.isFinite(height)) return null;
  return katanaBox(
    context.box.x,
    context.box.y,
    Math.max(0, ...measured.map((line) => line.width)),
    Math.round(height * 64) / 64,
  );
}

function katanaDrawioRichLabelMeasureNode(node) {
  const content = katanaDrawioLabelContentNode(node);
  if (!content || katanaDrawioLabelWhiteSpace(content) !== "nowrap") return null;
  return katanaDrawioRichLabelTreeSupported(content, content) &&
    katanaDrawioRichLabelHasInlineElement(content)
    ? content
    : null;
}

function katanaDrawioRichLabelHasInlineElement(node) {
  return (node.children ?? []).some(
    (child) =>
      ["span", "font", "b", "strong", "i", "em"].includes(child.localName) ||
      katanaDrawioRichLabelHasInlineElement(child),
  );
}

function katanaDrawioRichLabelTreeSupported(node, root) {
  if (node.nodeType === 3) return true;
  if (!["div", "span", "font", "b", "strong", "i", "em", "br"].includes(node.localName))
    return false;
  if (node !== root && node.localName === "div") return false;
  if (node.localName === "font" && (node.hasAttribute("size") || node.hasAttribute("face")))
    return false;
  return (node.children ?? []).every((child) => katanaDrawioRichLabelTreeSupported(child, root));
}

function katanaDrawioRichLabelVisit(node, inherited, css, lines, strut) {
  if (node.localName === "br") {
    lines.push({ runs: [], height: strut });
    return;
  }
  const font = katanaDrawioRichLabelFont(node, inherited, css);
  lines.at(-1).height = Math.max(lines.at(-1).height, katanaDrawioRichLabelLineHeight(node, font));
  if (node.nodeType === 3 && String(node._textContent ?? "") !== "") {
    lines.at(-1).runs.push({
      node,
      text: String(node._textContent),
      font,
      height: katanaDrawioRichLabelLineHeight(node.parentNode, font),
    });
  }
  if (node.nodeType !== 3) {
    for (const child of node.children ?? []) {
      katanaDrawioRichLabelVisit(child, font, css, lines, strut);
    }
  }
}

function katanaDrawioRichLabelFont(node, inherited, css) {
  const font = katanaResolveTextFont(node, inherited, css);
  const tag = node.localName;
  if (["b", "strong"].includes(tag) && !katanaDrawioRichAuthored(node, "font-weight")) {
    return { ...font, weight: 700 };
  }
  if (["i", "em"].includes(tag) && !katanaDrawioRichAuthored(node, "font-style")) {
    return { ...font, italic: true };
  }
  return font;
}

function katanaDrawioRichAuthored(node, name) {
  return Boolean(
    node.style?.getPropertyValue?.(name) ||
      node.getAttribute?.(name) ||
      katanaCssComputedStyleValue(node, name),
  );
}

function katanaDrawioRichLabelStrut(node) {
  const font = katanaResolvedNodeTextFont(node);
  const raw = String(node.style?.getPropertyValue?.("line-height") ?? "").trim();
  const match = raw.match(/^(\d+(?:\.\d+)?)(px)?$/);
  if (match) return match[2] ? Number(match[1]) : font.size * Number(match[1]);
  return katanaLineHeight(node);
}

function katanaDrawioRichLabelLineHeight(node, font) {
  const raw = String(node?.style?.getPropertyValue?.("line-height") ?? "").trim();
  const match = raw.match(/^(\d+(?:\.\d+)?)(px)?$/);
  if (match) return match[2] ? Number(match[1]) : font.size * Number(match[1]);
  const root = node;
  for (let current = root; current; current = current.parentNode) {
    const inherited = String(current.style?.getPropertyValue?.("line-height") ?? "").trim();
    const factor = inherited.match(/^\d+(?:\.\d+)?$/);
    if (factor) return font.size * Number(factor[0]);
  }
  return katanaLineHeight(node);
}

function katanaDrawioRichLabelMeasureLine(line) {
  const runs = katanaDrawioRichLabelTrimRuns(line.runs);
  if (!Number.isFinite(line.height) || runs.some((run) => !Number.isFinite(run.height)))
    return null;
  let width = 0;
  for (const run of runs) {
    const measured = katanaNativeTextWidth(run.node.parentNode ?? run.node, run.text, run.font);
    if (!Number.isFinite(measured)) return null;
    width += measured;
  }
  return {
    width,
    height: Math.max(line.height, ...runs.map((run) => run.height)),
  };
}

function katanaDrawioRichLabelTrimRuns(runs) {
  const normalized = runs
    .map((run) => ({ ...run, text: run.text.replace(/[\t\n\f\r ]+/g, " ") }))
    .filter((run) => run.text.length > 0);
  if (normalized.length === 0) return [];
  normalized[0].text = normalized[0].text.replace(/^ +/, "");
  normalized.at(-1).text = normalized.at(-1).text.replace(/ +$/, "");
  return normalized.filter((run) => run.text.length > 0);
}
