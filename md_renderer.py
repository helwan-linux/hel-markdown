"""Markdown -> HTML engine for HelwanMark.

Features on top of Python-Markdown "extra": task lists, ~~strike~~, ==highlight==,
GitHub alerts (> [!NOTE]), $math$ / $$math$$ (MathJax), ```mermaid diagrams,
Unicode heading ids and per-paragraph automatic text direction (Arabic/English mixed).

`rich=True`  -> output targeted at a full browser engine (QtWebEngine / exported HTML).
`rich=False` -> output simplified for Qt's QTextBrowser (no JavaScript).
"""
import html as _html
import re
import xml.etree.ElementTree as etree

import markdown
from markdown.extensions import Extension
from markdown.inlinepatterns import InlineProcessor
from markdown.preprocessors import Preprocessor
from markdown.treeprocessors import Treeprocessor

from translations import tr
from utils import first_strong_direction, slugify

MATHJAX_URL = "https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml.js"
MERMAID_URL = "https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"

PALETTES = {
    "light": dict(
        bg="#ffffff", fg="#1f2328", muted="#59636e", link="#0969da", border="#d1d9e0",
        th_bg="#f6f8fa", code_bg="#f3f4f6", quote="#59636e", quote_bar="#d1d9e0",
        mark="#fff3a3", kbd_bg="#f6f8fa", pygments="default", mermaid="default",
        alert=dict(note="#0969da", tip="#1a7f37", important="#8250df", warning="#9a6700", caution="#cf222e"),
        alert_bg=dict(note="#ddf4ff", tip="#dafbe1", important="#fbefff", warning="#fff8c5", caution="#ffebe9"),
    ),
    "dark": dict(
        bg="#1e1f22", fg="#e6e6e6", muted="#9da7b3", link="#79b8ff", border="#3d444d",
        th_bg="#2a2d31", code_bg="#2b2d31", quote="#9da7b3", quote_bar="#4b5360",
        mark="#6b5d00", kbd_bg="#2a2d31", pygments="monokai", mermaid="dark",
        alert=dict(note="#58a6ff", tip="#3fb950", important="#a371f7", warning="#d29922", caution="#f85149"),
        alert_bg=dict(note="#16283a", tip="#14291c", important="#2a1f3d", warning="#33290d", caution="#3a1a1c"),
    ),
}

ALERT_TYPES = ("note", "tip", "important", "warning", "caution")
ALERT_ICONS = {"note": "ℹ️", "tip": "💡", "important": "❗", "warning": "⚠️", "caution": "🛑"}


# --------------------------------------------------------------------------- #
# Markdown extension pieces
# --------------------------------------------------------------------------- #
_FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^\s`]*)")
_INLINE_CODE_RE = re.compile(r"(`+)(?:.+?)\1")
_INLINE_MATH_RE = re.compile(r"(?<![\\$\w])\$(?![\s$])([^$\n]+?)(?<![\s\\$])\$(?![\d$])")


class StashPreprocessor(Preprocessor):
    """Protects math and mermaid blocks from the Markdown parser."""

    def __init__(self, md, rich):
        super().__init__(md)
        self.rich = rich
        self.has_mermaid = False
        self.has_math = False

    def _math_html(self, tex, display):
        self.has_math = True
        tex = _html.escape(tex.strip("\n"), quote=False)
        if self.rich:
            if display:
                return '<div class="math-block">\\[%s\\]</div>' % tex
            return '<span class="math-inline">\\(%s\\)</span>' % tex
        if display:
            return '<p align="center"><i><code>%s</code></i></p>' % tex
        return "<i><code>%s</code></i>" % tex

    def _stash_inline(self, text):
        # Skip inline-code spans so `$x$` inside backticks stays literal.
        out, pos = [], 0
        for m in _INLINE_CODE_RE.finditer(text):
            out.append(self._sub_math(text[pos:m.start()]))
            out.append(m.group(0))
            pos = m.end()
        out.append(self._sub_math(text[pos:]))
        return "".join(out)

    def _sub_math(self, seg):
        if "$" not in seg:
            return seg
        return _INLINE_MATH_RE.sub(lambda m: self.md.htmlStash.store(self._math_html(m.group(1), False)), seg)

    def run(self, lines):
        out, i, n = [], 0, len(lines)
        while i < n:
            line = lines[i]
            fm = _FENCE_RE.match(line)
            if fm:
                indent, marker, lang = fm.groups()
                body, j, closed = [], i + 1, False
                while j < n:
                    s = lines[j].strip()
                    if s and set(s) == {marker[0]} and len(s) >= len(marker):
                        closed = True
                        break
                    body.append(lines[j])
                    j += 1
                if lang.lower() == "mermaid" and closed:
                    self.has_mermaid = True
                    src = _html.escape("\n".join(body), quote=False)
                    if self.rich:
                        h = '<pre class="mermaid">%s</pre>' % src
                    else:
                        h = '<pre><code>%s</code></pre>' % src
                    out += ["", self.md.htmlStash.store(h), ""]
                else:
                    out.extend(lines[i:(j + 1) if closed else j])
                i = (j + 1) if closed else j
                continue
            s = line.strip()
            if s.startswith("$$"):
                if len(s) > 4 and s.endswith("$$"):
                    out += ["", self.md.htmlStash.store(self._math_html(s[2:-2], True)), ""]
                    i += 1
                    continue
                if s == "$$" or not s.endswith("$$"):
                    j, body, closed = i + 1, [s[2:]] if len(s) > 2 else [], False
                    while j < n:
                        if "$$" in lines[j]:
                            before = lines[j].split("$$")[0]
                            if before.strip():
                                body.append(before)
                            closed = True
                            break
                        body.append(lines[j])
                        j += 1
                    if closed:
                        out += ["", self.md.htmlStash.store(self._math_html("\n".join(body), True)), ""]
                        i = j + 1
                        continue
            out.append(self._stash_inline(line))
            i += 1
        return out


class _SimpleInline(InlineProcessor):
    def __init__(self, pattern, tag, style=None):
        super().__init__(pattern)
        self.tag, self.style = tag, style

    def handleMatch(self, m, data):
        el = etree.Element(self.tag)
        if self.style:
            el.set("style", self.style)
        el.text = m.group(1)
        return el, m.start(0), m.end(0)


_TASK_RE = re.compile(r"^\s*\[([ xX])\]\s+")
_ALERT_RE = re.compile(r"^\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*", re.I)
_PLACEHOLDER_ONLY = re.compile("^\x02wzxhzdk:\\d+\x03$")
_DIR_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "td", "th", "dt", "dd", "div"}


class StructureTreeprocessor(Treeprocessor):
    def __init__(self, md, rich, lang, palette):
        super().__init__(md)
        self.rich, self.lang, self.pal = rich, lang, palette

    # ---- task lists
    def _tasks(self, root):
        for li in root.iter("li"):
            target = None
            if li.text and _TASK_RE.match(li.text):
                target = li
            elif len(li) and li[0].tag == "p" and li[0].text and _TASK_RE.match(li[0].text):
                target = li[0]
            if target is None:
                continue
            m = _TASK_RE.match(target.text)
            checked = m.group(1).lower() == "x"
            rest = target.text[m.end():]
            if self.rich:
                box = etree.Element("input", {"type": "checkbox", "disabled": "disabled"})
                if checked:
                    box.set("checked", "checked")
                box.tail = " " + rest
                target.text = ""
                target.insert(0, box)
                li.set("class", "task-list-item")
            else:
                target.text = ("☑ " if checked else "☐ ") + rest

    # ---- GitHub alerts
    def _alerts(self, root):
        for parent in list(root.iter()):
            for idx, child in enumerate(list(parent)):
                if child.tag != "blockquote" or not len(child):
                    continue
                first = child[0]
                if first.tag != "p" or not first.text:
                    continue
                m = _ALERT_RE.match(first.text)
                if not m:
                    continue
                kind = m.group(1).lower()
                first.text = first.text[m.end():]
                if not first.text.strip() and not len(first):
                    child.remove(first)
                color = self.pal["alert"][kind]
                bg = self.pal["alert_bg"][kind]
                child.set("class", "alert alert-" + kind)
                child.set("style", "border-left: 4px solid %s; background-color: %s; padding: 6px 12px;" % (color, bg))
                title = etree.Element("p")
                title.set("style", "color: %s; font-weight: bold; margin: 0 0 4px 0;" % color)
                title.text = "%s %s" % (ALERT_ICONS[kind], tr(self.lang, "alert_" + kind))
                child.insert(0, title)

    # ---- automatic direction
    def _directions(self, root):
        for el in root.iter():
            if el.tag in _DIR_TAGS and el.get("dir") is None:
                if el.tag == "div" and "footnote" not in (el.get("class") or ""):
                    continue
                txt = "".join(el.itertext())[:200]
                if el.tag == "p" and _PLACEHOLDER_ONLY.match(txt.strip()):
                    continue  # raw-html stash: must stay exactly "<p>placeholder</p>"
                d = first_strong_direction(txt)
                if d:
                    el.set("dir", d)
            elif el.tag in ("ul", "ol", "table") and el.get("dir") is None:
                d = first_strong_direction("".join(el.itertext())[:200])
                if d:
                    el.set("dir", d)

    def run(self, root):
        self._tasks(root)
        self._alerts(root)
        self._directions(root)


class HelExtension(Extension):
    def __init__(self, **kwargs):
        self.config = {"rich": [True, ""], "lang": ["en", ""], "palette": [PALETTES["light"], ""]}
        super().__init__(**kwargs)

    def extendMarkdown(self, md):
        rich = self.getConfig("rich")
        pre = StashPreprocessor(md, rich)
        md.preprocessors.register(pre, "hel_stash", 27)
        md._hel_pre = pre
        md.inlinePatterns.register(_SimpleInline(r"~~(?=\S)(.+?)(?<=\S)~~", "s"), "hel_del", 65)
        mark_style = "background-color: %s;" % self.getConfig("palette")["mark"]
        md.inlinePatterns.register(_SimpleInline(r"==(?=\S)(.+?)(?<=\S)==", "span", mark_style), "hel_mark", 64)
        md.treeprocessors.register(
            StructureTreeprocessor(md, rich, self.getConfig("lang"), self.getConfig("palette")),
            "hel_structure", 5)


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def render_markdown(text, rich=True, theme="light", lang="en"):
    """Return (body_html, info) where info has has_math / has_mermaid flags."""
    pal = PALETTES.get(theme, PALETTES["light"])
    md = markdown.Markdown(
        extensions=[
            "extra", "sane_lists", "toc", "codehilite",
            HelExtension(rich=rich, lang=lang, palette=pal),
        ],
        extension_configs={
            "toc": {"slugify": slugify, "permalink": False},
            "codehilite": {"noclasses": True, "guess_lang": False, "pygments_style": pal["pygments"]},
        },
    )
    body = md.convert(text)
    pre = md._hel_pre
    return body, {"has_math": pre.has_math, "has_mermaid": pre.has_mermaid}


def build_css(theme="light", rich=True, font_size=15, base_font="Segoe UI, Noto Sans, Arial, sans-serif"):
    p = PALETTES.get(theme, PALETTES["light"])
    css = """
body {{ font-family: {font}; font-size: {fs}px; color: {fg}; background-color: {bg}; line-height: 1.6; }}
a {{ color: {link}; }}
h1, h2, h3, h4, h5, h6 {{ font-weight: 600; margin-top: 1.2em; margin-bottom: 0.5em; }}
h1 {{ font-size: 2em; border-bottom: 1px solid {border}; padding-bottom: 0.25em; }}
h2 {{ font-size: 1.5em; border-bottom: 1px solid {border}; padding-bottom: 0.2em; }}
h3 {{ font-size: 1.25em; }}
table {{ border-collapse: collapse; margin: 10px 0; }}
th, td {{ border: 1px solid {border}; padding: 6px 12px; }}
th {{ background-color: {th_bg}; font-weight: bold; }}
pre {{ background-color: {code_bg}; padding: 12px; border-radius: 6px; }}
code {{ font-family: 'JetBrains Mono', 'DejaVu Sans Mono', 'Courier New', monospace; font-size: 0.92em; }}
p code, li code, td code {{ background-color: {code_bg}; padding: 1px 5px; border-radius: 4px; }}
blockquote {{ color: {quote}; border-left: 4px solid {quote_bar}; margin-left: 0; padding-left: 14px; }}
kbd {{ font-family: monospace; padding: 2px 6px; border: 1px solid {border}; border-radius: 4px; background-color: {kbd_bg}; font-size: 0.9em; }}
hr {{ border: 0; border-top: 1px solid {border}; }}
img {{ max-width: 100%; }}
del, s {{ color: {muted}; }}
""".format(font=base_font, fs=font_size, **p)
    if rich:
        css += """
body {{ max-width: 920px; margin: 0 auto; padding: 24px 32px 64px; }}
pre {{ overflow-x: auto; }}
table {{ display: block; overflow-x: auto; max-width: 100%; }}
tr:nth-child(2n) td {{ background-color: {th_bg}; }}
.codehilite {{ margin: 12px 0; }}
.codehilite pre {{ margin: 0; }}
.math-block {{ overflow-x: auto; margin: 1em 0; text-align: center; }}
pre.mermaid {{ background: transparent; text-align: center; }}
li.task-list-item {{ list-style: none; margin-left: -1.4em; }}
li.task-list-item input {{ margin-right: 6px; }}
.footnote {{ font-size: 0.9em; color: {muted}; }}
.alert {{ border-radius: 0 6px 6px 0; margin: 12px 0; }}
::selection {{ background: {link}55; }}
@media print {{ body {{ max-width: none; padding: 0; color: #000; background: #fff; }} }}
""".format(**p)
    else:
        css += "\n.footnote {{ font-size: 0.9em; }}\n"
    return css


_SHELL_JS = r"""
window.__scrollFrac = 0;
window.setContent = function (html) {
  var c = document.getElementById('content');
  var y = window.scrollY;
  c.innerHTML = html;
  window.scrollTo(0, y);
  window.__typeset();
};
window.__typeset = function () {
  var c = document.getElementById('content');
  try { if (window.MathJax && MathJax.typesetPromise) { MathJax.typesetPromise([c]).catch(function(){}); } } catch (e) {}
  try {
    if (window.mermaid) {
      var nodes = c.querySelectorAll('pre.mermaid');
      if (nodes.length) { mermaid.run({nodes: nodes}).catch(function(){}); }
    }
  } catch (e) {}
};
window.setScrollFraction = function (f) {
  var max = document.documentElement.scrollHeight - window.innerHeight;
  window.scrollTo(0, Math.max(0, max) * f);
};
window.getScrollFraction = function () {
  var max = document.documentElement.scrollHeight - window.innerHeight;
  return max > 0 ? window.scrollY / max : 0;
};
window.scrollToId = function (id) {
  var el = document.getElementById(id) || document.getElementsByName(id)[0];
  if (el) { el.scrollIntoView(); }
};
"""


def build_shell_html(theme="light", font_size=15):
    """Static page used by the QtWebEngine preview; content is injected via JS."""
    p = PALETTES.get(theme, PALETTES["light"])
    return """<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>{css}</style>
<script>
window.MathJax = {{ tex: {{ inlineMath: [['\\\\(', '\\\\)']], displayMath: [['\\\\[', '\\\\]']] }}, startup: {{ typeset: false }} }};
{js}
</script>
<script defer src="{mj}" onload="window.__typeset()"></script>
<script defer src="{mm}" onload="mermaid.initialize({{startOnLoad:false, theme:'{mt}'}}); window.__typeset()"></script>
</head><body><article id="content"></article></body></html>""".format(
        css=build_css(theme, True, font_size), js=_SHELL_JS, mj=MATHJAX_URL, mm=MERMAID_URL, mt=p["mermaid"])


def build_export_html(text, title="Document", theme="light", lang="en", font_size=15):
    """Standalone HTML document (what 'Export HTML' writes)."""
    body, info = render_markdown(text, rich=True, theme=theme, lang=lang)
    p = PALETTES.get(theme, PALETTES["light"])
    scripts = ""
    if info["has_math"]:
        scripts += ("<script>window.MathJax={tex:{inlineMath:[['\\\\(','\\\\)']],displayMath:[['\\\\[','\\\\]']]}};</script>\n"
                    '<script async src="%s"></script>\n' % MATHJAX_URL)
    if info["has_mermaid"]:
        scripts += ('<script src="%s"></script>\n<script>mermaid.initialize({startOnLoad:true,theme:"%s"});</script>\n'
                    % (MERMAID_URL, p["mermaid"]))
    return ('<!DOCTYPE html>\n<html lang="%s"><head><meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>%s</title>\n'
            "<style>%s</style>\n%s</head><body>\n%s\n</body></html>\n"
            % (lang, _html.escape(title), build_css(theme, True, font_size), scripts, body))


def build_fallback_html(text, theme="light", lang="en", font_size=15):
    """Full HTML for the QTextBrowser backend."""
    body, _ = render_markdown(text, rich=False, theme=theme, lang=lang)
    return "<html><head><style>%s</style></head><body>%s</body></html>" % (build_css(theme, False, font_size), body)
