"""Server-side cleaning of SVG and HTML. The browser cleans again (DOMPurify) and shows it in a sandboxed frame."""
import re
from html.parser import HTMLParser

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

BAD_SVG_TAGS = {"script", "foreignobject", "iframe", "object", "embed", "audio", "video", "handler", "listener"}
URL_ATTRS = {"href", f"{{{XLINK_NS}}}href", "src"}
CSS_URL_RE = re.compile(r"url\s*\(\s*['\"]?\s*(?!#)[^)]*\)", re.IGNORECASE)


class MarkupError(Exception):
    """The SVG or HTML could not be used. The message is fed back to the model."""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _bad_url(value: str) -> bool:
    v = value.strip().lower()
    return not v.startswith("#") and not v.startswith("data:image/")


def clean_svg(code: str) -> str:
    try:
        root = SafeET.fromstring(code.strip().encode("utf-8"))
    except (ET.ParseError, DefusedXmlException) as exc:
        raise MarkupError(f"The SVG is not valid XML: {exc}") from exc
    if _local(root.tag) != "svg":
        raise MarkupError("The root element must be <svg>.")
    if SVG_NS not in root.tag:
        root.tag = f"{{{SVG_NS}}}svg"
    _scrub(root)
    if "viewBox" not in root.attrib and not ("width" in root.attrib and "height" in root.attrib):
        root.set("viewBox", "0 0 400 300")
    return ET.tostring(root, encoding="unicode")


def _scrub(element: ET.Element) -> None:
    for child in list(element):
        if _local(child.tag) in BAD_SVG_TAGS:
            element.remove(child)
        else:
            _scrub(child)
    for name in list(element.attrib):
        value = element.attrib[name]
        lname = name.lower()
        if lname.startswith("on"):
            del element.attrib[name]
        elif name in URL_ATTRS or lname.endswith("href"):
            if _bad_url(value):
                del element.attrib[name]
        elif "javascript:" in value.lower():
            del element.attrib[name]
        elif CSS_URL_RE.search(value):
            element.attrib[name] = CSS_URL_RE.sub("none", value)
    if _local(element.tag) == "style" and element.text:
        element.text = CSS_URL_RE.sub("none", element.text.replace("@import", "/*import*/"))


class _HtmlCleaner(HTMLParser):
    DROP = {"script", "iframe", "object", "embed", "link", "meta", "base", "form", "frame", "frameset", "applet"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.DROP:
            self._skip += 1 if tag not in ("link", "meta", "base") else 0
            return
        if self._skip:
            return
        kept = []
        for name, value in attrs:
            value = value or ""
            if name.startswith("on") or "javascript:" in value.lower():
                continue
            if name in ("src", "href", "srcset", "action", "formaction") and _bad_url(value):
                continue
            if name == "style":
                value = CSS_URL_RE.sub("none", value)
            kept.append(f' {name}="{value.replace(chr(34), "&quot;")}"')
        self.out.append(f"<{tag}{''.join(kept)}>")

    def handle_startendtag(self, tag, attrs):
        if tag in self.DROP:
            return
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag in self.DROP:
            if tag not in ("link", "meta", "base") and self._skip:
                self._skip -= 1
            return
        if not self._skip:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)


def clean_html(code: str) -> str:
    if not code.strip():
        raise MarkupError("The HTML was empty.")
    cleaner = _HtmlCleaner()
    cleaner.feed(code)
    cleaner.close()
    body = "".join(cleaner.out).replace("@import", "/*import*/")
    body = CSS_URL_RE.sub("none", body)
    if "<html" not in body.lower():
        body = f'<!doctype html><html><head><meta charset="utf-8"></head><body>{body}</body></html>'
    return body
