function katanaDrawioLabelClientBox(context) {
  const node = katanaDrawioLabelMeasureNode(context.node);
  if (!node) return null;
  const lines = katanaDrawioLabelLines(node);
  if (lines.length === 0 || lines.every((line) => line.length === 0)) return null;
  const font = katanaResolvedNodeTextFont(node);
  const widths = lines.map((line) => katanaNativeTextWidth(node, line, font));
  if (widths.some((width) => width === null)) return null;
  const available = katanaNearestExplicitClientWidth(node.parentNode);
  const naturalWidth = Math.max(...widths);
  const layout =
    katanaDrawioLabelWhiteSpace(node) === "normal" && available !== null
      ? katanaDrawioWrappedLabelLayout(node, lines, naturalWidth, available, font)
      : { width: naturalWidth, count: lines.length };
  const height = layout.count * katanaDrawioQuantizedLineHeight(node);
  return katanaBox(context.box.x, context.box.y, layout.width, height);
}

function katanaDrawioLabelMeasureNode(node) {
  const content = katanaDrawioLabelContentNode(node);
  return content && katanaDrawioLabelContentOnly(content) ? content : null;
}

function katanaDrawioLabelContentNode(node) {
  if (
    globalThis.__katanaDrawioRequest === undefined ||
    node?.localName !== "div" ||
    !katanaDrawioLabelInForeignObject(node)
  )
    return null;
  const display = String(node.style?.getPropertyValue?.("display") ?? "").trim();
  if (display === "inline-block") return node;
  if (display !== "block" && display !== "") return null;
  const fontSize = Number.parseFloat(node.style?.getPropertyValue?.("font-size") ?? "");
  const children = node.children ?? [];
  const child = children[0];
  const valid =
    fontSize === 0 &&
    children.length === 1 &&
    child?.localName === "div" &&
    String(child.style?.getPropertyValue?.("display") ?? "").trim() === "inline-block";
  return valid ? child : null;
}

function katanaDrawioLabelInForeignObject(node) {
  let current = node.parentNode;
  while (current) {
    if (current.localName === "foreignobject") return true;
    current = current.parentNode;
  }
  return false;
}

function katanaDrawioLabelContentOnly(node) {
  return (node.children ?? []).every(
    (child) =>
      child.localName === "br" ||
      child.localName === "#text" ||
      (child.localName === "div" && katanaDrawioSimpleLabelRow(child)),
  );
}

function katanaDrawioSimpleLabelRow(node) {
  return (
    !String(node.getAttribute?.("style") ?? "").trim() &&
    (node.children ?? []).every((child) => child.localName === "#text")
  );
}

function katanaDrawioLabelLines(node) {
  const lines = [""];
  const appendText = (current) => {
    const own = String(current?._textContent ?? "");
    lines[lines.length - 1] += own;
  };
  const append = (current) => {
    appendText(current);
    for (const child of current.children ?? []) {
      if (child.localName === "br") {
        lines.push("");
      } else if (child.localName === "div" && katanaDrawioSimpleLabelRow(child)) {
        if (lines.at(-1) !== "") lines.push("");
        append(child);
        lines.push("");
      } else {
        appendText(child);
      }
    }
  };
  append(node);
  const normalized = lines.map((line) =>
    line.replace(/[\t\n\f\r ]+/g, " ").replace(/^ +| +$/g, ""),
  );
  if (normalized.length > 1 && normalized.at(-1) === "") normalized.pop();
  return normalized;
}

function katanaDrawioLabelWhiteSpace(node) {
  return String(node.style?.getPropertyValue?.("white-space") ?? "normal").trim() || "normal";
}

function katanaDrawioWrappedLabelLayout(node, lines, naturalWidth, available, font) {
  if (naturalWidth <= available) return { width: naturalWidth, count: lines.length };
  const words = lines.map((line) =>
    line
      .split(" ")
      .filter(Boolean)
      .map((word) => katanaNativeTextWidth(node, word, font) ?? 0),
  );
  const minimum = Math.max(0, ...words.flat());
  const width = Math.max(minimum, available);
  const space = katanaNativeTextWidth(node, " ", font) ?? 0;
  const count = words.reduce(
    (total, line) => total + katanaDrawioWrappedLineCount(line, space, width),
    0,
  );
  return { width, count };
}

function katanaDrawioWrappedLineCount(words, space, limit) {
  let lines = 1;
  let width = 0;
  for (const word of words) {
    if (width > 0 && width + space + word > limit) {
      lines += 1;
      width = word;
    } else {
      width += (width > 0 ? space : 0) + word;
    }
  }
  return lines;
}

function katanaDrawioQuantizedLineHeight(node) {
  const lineHeight = katanaHtmlCssLineHeight(node);
  return Math.floor(lineHeight * 64) / 64;
}
