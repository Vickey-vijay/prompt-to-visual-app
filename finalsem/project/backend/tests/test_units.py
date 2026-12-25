"""Unit tests for the pure parts: extractor, markup cleaning and the sandbox."""
import pytest

from app.extract import ExtractError, extract_visual, strip_visual
from app.render.markup import MarkupError, clean_html, clean_svg
from app.render.sandbox import SandboxError, check_code, run_chart_code

PNG_MAGIC = b"\x89PNG"


# ---- extractor ----
def test_extract_basic():
    r = extract_visual('Hello.\n<visual type="svg"><svg/></visual>')
    assert (r.visual_type, r.code, r.text) == ("svg", "<svg/>", "Hello.")


def test_extract_strips_markdown_fence():
    r = extract_visual('<visual type="chart">\n```python\nprint(1)\n```\n</visual>')
    assert r.code == "print(1)"


def test_extract_missing_tag():
    with pytest.raises(ExtractError):
        extract_visual("I cannot do that.")


def test_extract_bad_type_and_empty():
    with pytest.raises(ExtractError):
        extract_visual('<visual type="exe">x</visual>')
    with pytest.raises(ExtractError):
        extract_visual('<visual type="svg">   </visual>')


def test_strip_visual_keeps_only_text():
    assert strip_visual('Nice.<visual type="svg"><svg/></visual>') == "Nice."


# ---- markup ----
def test_clean_svg_removes_script_and_handlers():
    out = clean_svg('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script>'
                    '<rect onclick="x()" width="5" height="5"/></svg>')
    assert "script" not in out and "onclick" not in out and "rect" in out


def test_clean_svg_blocks_external_href_keeps_internal():
    out = clean_svg('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
                    '<use xlink:href="http://evil.test/x.svg#a"/><use href="#ok"/></svg>')
    assert "evil.test" not in out and 'href="#ok"' in out


def test_clean_svg_invalid_xml_and_wrong_root():
    with pytest.raises(MarkupError):
        clean_svg("<svg><rect></svg>")
    with pytest.raises(MarkupError):
        clean_svg("<div></div>")


def test_clean_svg_rejects_entity_bomb():
    bomb = '<!DOCTYPE s [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><svg xmlns="http://www.w3.org/2000/svg">&b;</svg>'
    with pytest.raises(MarkupError):
        clean_svg(bomb)


def test_clean_html_drops_script_iframe_and_events():
    out = clean_html('<div onclick="x()">Hi<script>alert(1)</script><iframe src="http://x"></iframe>'
                     '<img src="http://x/a.png"><a href="javascript:alert(1)">l</a></div>')
    for bad in ("script", "iframe", "onclick", "javascript:", "http://x"):
        assert bad not in out
    assert "Hi" in out and out.lower().startswith("<!doctype html>")


def test_clean_html_empty():
    with pytest.raises(MarkupError):
        clean_html("  ")


# ---- sandbox: static checks ----
@pytest.mark.parametrize("code", [
    "import os",
    "import subprocess",
    "from os import path",
    "import socket",
    "open('x.txt','w')",
    "eval('1')",
    "x = ().__class__",
    "__import__('os')",
    "getattr(1, 'real')",
    "from . import x",
])
def test_check_code_rejects(code):
    with pytest.raises(SandboxError):
        check_code(code)


def test_check_code_accepts_chart_code():
    check_code("import matplotlib.pyplot as plt\nimport numpy as np\nplt.plot(np.arange(3))\nplt.savefig('output.png')")


def test_check_code_syntax_error_has_line():
    with pytest.raises(SandboxError, match="line 2"):
        check_code("x = 1\ny = (")


# ---- sandbox: real runs (separate process) ----
def test_run_chart_returns_png():
    png = run_chart_code('import matplotlib.pyplot as plt\nplt.bar(["a","b"],[1,2])\nplt.savefig("output.png")')
    assert png.startswith(PNG_MAGIC) and len(png) > 1000


def test_run_chart_autosaves_open_figure():
    assert run_chart_code("import matplotlib.pyplot as plt\nplt.plot([1,2,3])").startswith(PNG_MAGIC)


def test_run_chart_timeout():
    with pytest.raises(SandboxError, match="longer than 2 seconds"):
        run_chart_code("while True:\n    pass", timeout=2)


def test_run_chart_memory_limit():
    with pytest.raises(SandboxError, match="memory"):
        run_chart_code("import numpy as np\nx = np.ones((20000, 20000))", timeout=20, memory_mb=300)


def test_run_chart_runtime_error_reported():
    with pytest.raises(SandboxError, match="ZeroDivisionError"):
        run_chart_code("x = 1 / 0")


def test_run_chart_no_picture():
    with pytest.raises(SandboxError, match="did not save"):
        run_chart_code("x = 1 + 1")
