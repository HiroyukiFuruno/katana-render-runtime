import { describe, expect, test } from "bun:test";
import { prepareDrawioSource } from "./official-renderer";

describe("prepareDrawioSource", () => {
  test("keeps the existing first-model projection for normal mxfile input", () => {
    const source = `<mxfile><diagram id="first"><mxGraphModel><root><mxCell id="first"/></root></mxGraphModel></diagram><diagram id="second"><mxGraphModel><root><mxCell id="second"/></root></mxGraphModel></diagram></mxfile>`;

    expect(prepareDrawioSource(source)).toContain('id="first"');
    expect(prepareDrawioSource(source)).not.toContain('id="second"');
    expect(prepareDrawioSource(source)).not.toContain("<mxfile");
  });

  test("preserves an mxfile containing a linked background page", () => {
    const source = `<mxfile><diagram id="first"><mxGraphModel backgroundImage="data:page/id,second"><root/></mxGraphModel></diagram><diagram id="second"><mxGraphModel><root/></mxGraphModel></diagram></mxfile>`;

    expect(prepareDrawioSource(source)).toBe(source);
  });
});
