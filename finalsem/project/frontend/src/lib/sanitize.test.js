import { describe, expect, it } from "vitest";
import { cleanMarkup, frameDocument } from "./sanitize";

describe("cleanMarkup", () => {
  it("removes scripts and event handlers", () => {
    const out = cleanMarkup('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script><rect onclick="x()" width="5" height="5"/></svg>');
    expect(out).not.toContain("script");
    expect(out).not.toContain("onclick");
    expect(out).toContain("rect");
  });

  it("keeps SMIL animation so animated SVG still moves", () => {
    const out = cleanMarkup(
      '<svg xmlns="http://www.w3.org/2000/svg"><circle r="5"><animate attributeName="cy" values="0;10;0" dur="1s" repeatCount="indefinite"/></circle></svg>'
    );
    expect(out).toContain("<animate");
    expect(out).toContain('attributeName="cy"');
    expect(out).toContain('repeatCount="indefinite"');
  });

  it("keeps CSS keyframe animation inside a style element", () => {
    const out = cleanMarkup('<svg xmlns="http://www.w3.org/2000/svg"><style>@keyframes s{to{opacity:0}}</style><rect width="4" height="4"/></svg>');
    expect(out).toContain("@keyframes");
  });

  it("removes javascript links and iframes from html", () => {
    const out = cleanMarkup('<div><a href="javascript:alert(1)">x</a><iframe src="https://example.com"></iframe></div>');
    expect(out).not.toContain("javascript:");
    expect(out).not.toContain("iframe");
  });
});

describe("frameDocument", () => {
  it("wraps markup in a full document", () => {
    const doc = frameDocument("svg", '<svg xmlns="http://www.w3.org/2000/svg"></svg>');
    expect(doc.startsWith("<!doctype html>")).toBe(true);
    expect(doc).toContain("<svg");
  });
});
