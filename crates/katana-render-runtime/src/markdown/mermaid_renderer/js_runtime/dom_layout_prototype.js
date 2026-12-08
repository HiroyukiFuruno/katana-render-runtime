Object.defineProperty(KatanaNode.prototype, "textContent", {
  configurable: true,
  get() {
    return katanaTextContent(this);
  },
  set(value) {
    this._textContent = String(value ?? "");
    this.children = [];
    this.childNodes = this.children;
  },
});

Object.defineProperty(KatanaNode.prototype, "innerText", {
  get() {
    return katanaInnerText(this);
  },
  set(value) {
    this.textContent = value;
  },
});

Object.defineProperty(KatanaNode.prototype, "nodeValue", {
  get() {
    return this.nodeType === 3 ? this.textContent : null;
  },
  set(value) {
    if (this.nodeType === 3) {
      this.textContent = value;
    }
  },
});

KatanaNode.prototype.append = function append(...values) {
  for (const value of values) {
    this.appendChild(katanaNodeValue(value));
  }
};

KatanaNode.prototype.prepend = function prepend(...values) {
  for (const value of values.reverse()) {
    this.insertBefore(katanaNodeValue(value), this.firstChild);
  }
};

KatanaNode.prototype.replaceChildren = function replaceChildren(...values) {
  this.children = [];
  this.childNodes = this.children;
  this.append(...values);
};

KatanaNode.prototype.contains = function contains(candidate) {
  if (this === candidate) {
    return true;
  }
  return katanaNodeChildren(this).some((child) => child.contains(candidate));
};

function katanaNodeChildren(node) {
  return node.children ?? [];
}

function katanaInnerText(node) {
  if (!node) {
    return "";
  }
  if (node.localName === "br") {
    return "\n";
  }
  if (katanaIsHiddenLayoutNode(node)) {
    return "";
  }
  return `${katanaOwnText(node)}${katanaNodeChildren(node).map(katanaInnerText).join("")}`;
}

KatanaNode.prototype.text = function text(...values) {
  if (values.length === 0) return this.textContent;
  this.textContent = values[0];
  return this;
};

KatanaNode.prototype.getBBox = function getBBox() {
  return katanaMeasuredBox(this);
};

KatanaNode.prototype.getTotalLength = function getTotalLength() {
  if (this.localName !== "path") return 0;
  /** @type {typeof globalThis & { __katanaSvgPathLength?: (pathData: string) => number }} */
  const host = globalThis;
  const bridge = host.__katanaSvgPathLength;
  if (typeof bridge !== "function") throw new Error("SVG path length bridge is unavailable");
  return bridge(this.getAttribute("d") ?? "");
};

KatanaNode.prototype.getBoundingClientRect = function getBoundingClientRect() {
  const box = katanaElementClientBox(this);
  return { ...box, top: box.y, left: box.x, right: box.x + box.width, bottom: box.y + box.height };
};

KatanaNode.prototype.getComputedTextLength = function getComputedTextLength() {
  if (globalThis.__katanaMermaidDiagramType === "block") {
    const text = katanaTextContent(this);
    if (/^\u00a0+$/.test(text)) {
      return Math.max(16, text.replace(/\u00a0/g, "&nbsp;").length * 8);
    }
  }
  return Math.max(16, katanaTextContent(this).length * 8);
};

KatanaNode.prototype.getScreenCTM = function getScreenCTM() {
  return { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0, inverse: () => this.getScreenCTM() };
};

KatanaNode.prototype.createSVGPoint = function createSVGPoint() {
  return {
    x: 0,
    y: 0,
    matrixTransform() {
      return { x: this.x, y: this.y };
    },
  };
};

Object.defineProperties(KatanaNode.prototype, {
  clientWidth: {
    get() {
      return Math.ceil(katanaElementClientBox(this).width);
    },
  },
  clientHeight: {
    get() {
      return Math.ceil(katanaElementClientBox(this).height);
    },
  },
  offsetWidth: {
    get() {
      return katanaElementOffsetDimension(this, "width");
    },
  },
  offsetHeight: {
    get() {
      return katanaElementOffsetDimension(this, "height");
    },
  },
  scrollWidth: {
    get() {
      return Math.ceil(katanaElementClientBox(this).width);
    },
  },
  scrollHeight: {
    get() {
      return Math.ceil(katanaElementClientBox(this).height);
    },
  },
});

function katanaElementOffsetDimension(node, dimension) {
  const value = katanaElementClientBox(node)[dimension];
  return katanaDrawioLabelMeasureNode(node) || katanaDrawioRichLabelMeasureNode(node)
    ? Math.round(value)
    : Math.ceil(value);
}

function katanaElementClientBox(node) {
  return katanaMeasuredClientBox(node);
}
