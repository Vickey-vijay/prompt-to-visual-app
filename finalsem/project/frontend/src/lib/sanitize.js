// Second line of defence for generated SVG and HTML: DOMPurify here, a sandboxed iframe where it is shown.
import DOMPurify from "dompurify";

// SMIL animation tags and attributes are needed for animated SVG; scripts and event handlers stay blocked.
const ADD_TAGS = ["animate", "animateTransform", "animateMotion", "set", "mpath"];
const ADD_ATTR = [
  "attributeName", "values", "keyTimes", "keySplines", "calcMode", "dur", "begin", "end", "repeatCount",
  "repeatDur", "from", "to", "by", "additive", "accumulate", "path", "rotate", "restart",
];

export function cleanMarkup(markup) {
  return DOMPurify.sanitize(markup, {
    USE_PROFILES: { html: true, svg: true, svgFilters: true },
    ADD_TAGS,
    ADD_ATTR,
    FORBID_TAGS: ["script", "iframe", "object", "embed", "form", "foreignObject"],
    FORBID_ATTR: ["onload", "onclick", "onerror", "onmouseover"],
    WHOLE_DOCUMENT: false,
  });
}

// A complete document for the iframe. The iframe has an empty sandbox attribute, so nothing in it can run script.
export function frameDocument(visualType, markup) {
  const body = cleanMarkup(markup);
  const css =
    visualType === "svg"
      ? "html,body{margin:0;height:100%;background:#fff}svg{display:block;width:100%;height:100%}"
      : "html,body{margin:0;background:#fff;font-family:system-ui,sans-serif}";
  return `<!doctype html><html><head><meta charset="utf-8"><style>${css}</style></head><body>${body}</body></html>`;
}
