#!/usr/bin/env python3
"""Check a design or review page before it is published.

Usage: python3 check_page.py <index.html> [--no-render]

Structure (always):
  - the <head> is the template's, unchanged apart from <title> and the claude:search meta,
    so the styles and the script can't be lost or edited (a lost <style> tag shows the CSS
    as text at the top of the page)
  - the page shell is there: the sidebar <nav class="toc">, <main class="paper">, a header
    with an <h1> and a status label, and every <section> has an id and an <h2>
  - tags are closed, ids are unique, links inside the page point to something
  - every diagram is valid SVG with a viewBox and a width
  - only the template's classes, no style="" outside diagrams, no Markdown left in the text,
    no Mermaid, no {{placeholders}} from the start files, and nothing loaded from outside the
    page (claude.ai blocks it)
Render (when Chrome, Chromium or Edge is installed): opens the page in a headless browser,
confirms the page's script ran and built the sidebar, and saves a screenshot beside the page
(check-page.png) to look at once before publishing.

Prints every problem and exits 1, or prints OK and exits 0.
"""
import html.entities
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "design-template.html"
BALANCED = ("section", "div", "svg", "table", "header", "figure", "ul", "ol", "details", "nav",
            "main", "dl", "pre", "label")
SET_BY_SCRIPT = {"on", "box", "done"}
MARKDOWN = [
    (re.compile(r"\*\*[^*\n]+\*\*"), "**bold**"),
    (re.compile(r"(^|\n)\s*#{1,6} \S"), "a # heading"),
    (re.compile(r"```"), "a ``` code fence"),
    (re.compile(r"\[[^\]\n]+\]\((https?://|#)"), "a [text](link)"),
]
MERMAID = re.compile(r"^\s*(graph (TD|TB|LR|RL|BT)|flowchart |sequenceDiagram|stateDiagram|classDiagram|erDiagram)")


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def head_parts(raw):
    """The <head>, split into what must match the template and what each page sets."""
    m = re.search(r"<head>(.*?)</head>", raw, re.S | re.I)
    head = m.group(1) if m else ""
    style = re.search(r"<style>(.*?)</style>", head, re.S)
    script = re.search(r"<script>(.*?)</script>", head, re.S)
    rest = re.sub(r"<title>.*?</title>", "", head, flags=re.S)
    rest = re.sub(r'<meta name="claude:search"[^>]*>', "", rest)
    rest = re.sub(r"<style>.*?</style>", "", rest, flags=re.S)
    rest = re.sub(r"<script>.*?</script>", "", rest, flags=re.S)
    return (norm(style.group(1)) if style else None, norm(script.group(1)) if script else None, norm(rest))


def template_classes(raw):
    style = re.search(r"<style>(.*?)</style>", raw, re.S)
    css = re.sub(r"/\*.*?\*/", "", style.group(1), flags=re.S) if style else ""
    return set(re.findall(r"\.([A-Za-z][\w-]*)", css)) | SET_BY_SCRIPT


class PageCheck(HTMLParser):
    def __init__(self, classes):
        super().__init__(convert_charrefs=True)
        self.classes = classes
        self.errors, self.where = [], "before"   # before → head → after-head → body → after
        self.style_open = self.style_close = 0
        self.in_raw = None                        # "style" | "script" | "title"
        self.title = ""
        self.search_meta = False
        self.depth = {t: 0 for t in BALANCED}
        self.closed_early = set()
        self.ids, self.links, self.reviews = {}, [], []
        self.unknown = {}
        self.svg = self.pre = self.code = 0
        self.shell = {"nav.toc": False, "main.paper": False, "header": False, "h1": False, "status": False}
        self.in_header = self.in_meta = 0
        self.section = None                       # [id, has_h2, line]
        self.sections = []
        self.table_head = []

    def line(self):
        return self.getpos()[0]

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        cls = a.get("class", "").split()
        if tag == "head":
            self.where = "head"
        elif tag == "body":
            self.where = "body"
        elif tag == "style":
            self.style_open += 1
            if self.where != "head":
                self.errors.append(f"<style> outside <head> (line {self.line()}): all styles come from the template")
        elif tag == "script":
            if self.where != "head":
                self.errors.append(f"<script> in the body (line {self.line()}): the page's only script is the template's")
            if a.get("src"):
                self.errors.append(f"<script src> (line {self.line()}): claude.ai blocks most outside scripts")
        if tag in ("style", "script", "title"):
            self.in_raw = tag
        if tag == "meta" and a.get("name") == "claude:search" and a.get("content", "").strip():
            self.search_meta = True
        if tag == "svg":
            self.svg += 1
        if tag == "pre":
            self.pre += 1
            if "mermaid" in cls:
                self.errors.append(f"a Mermaid block (line {self.line()}): Mermaid doesn't render, draw an inline SVG")
        if tag == "code":
            self.code += 1
        if tag == "img" and not a.get("src", "").startswith("data:"):
            self.errors.append(f"<img> loading a file (line {self.line()}): claude.ai blocks outside images; draw an SVG")
        if tag in ("iframe", "object", "embed"):
            self.errors.append(f"<{tag}> (line {self.line()}) is not allowed in the page")
        if tag == "link" and self.where == "body":
            self.errors.append(f"<link> in the body (line {self.line()})")
        if "sample" in cls:
            self.errors.append('template leftover: the sample line (class="sample") is still there')
        if self.where == "body":
            if "style" in a and not self.svg:
                self.errors.append(f'style="" on <{tag}> (line {self.line()}): use the template\'s classes instead')
            for c in cls:
                if c not in self.classes:
                    self.unknown.setdefault(c, self.line())
            if tag == "nav" and "toc" in cls:
                self.shell["nav.toc"] = True
            if tag == "main" and "paper" in cls:
                self.shell["main.paper"] = True
                if not a.get("data-kind"):
                    self.errors.append('<main class="paper"> needs data-kind ("Design spec" or "Implementation review")')
            if tag == "header":
                self.shell["header"] = True
                self.in_header += 1
            if tag == "h1":
                self.shell["h1"] = True
            if tag == "dl" and "meta" in cls and self.in_header:
                self.in_meta += 1
            if "tag" in cls and self.in_meta:
                self.shell["status"] = True
            if tag == "section":
                if self.section:
                    self.errors.append(f"<section> inside another section (line {self.line()})")
                self.section = [a.get("id", ""), False, self.line()]
            if tag == "h2" and self.section:
                self.section[1] = True
            if tag == "table":
                self.table_head.append([self.line(), False])
            if tag == "thead" and self.table_head:
                self.table_head[-1][1] = True
            if tag == "a" and a.get("href", "").startswith("#") and len(a["href"]) > 1:
                self.links.append((a["href"][1:], self.line()))
            if tag == "input" and "data-review" in a:
                self.reviews.append((a["data-review"], self.line()))
        if "id" in a and self.where == "body":
            if a["id"] in self.ids:
                self.errors.append(f'id "{a["id"]}" is used twice (lines {self.ids[a["id"]]} and {self.line()}); '
                                   "in diagrams this breaks the arrowheads")
            self.ids.setdefault(a["id"], self.line())
        if tag in BALANCED:
            self.depth[tag] += 1

    def handle_startendtag(self, tag, attrs):
        # <svg/>, <div/> and the like open and close at once
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "head":
            self.where = "after-head"
        elif tag == "body":
            self.where = "after"
        if tag == "style":
            self.style_close += 1
        if tag == self.in_raw:
            self.in_raw = None
        if tag == "svg":
            self.svg = max(0, self.svg - 1)
        if tag == "pre":
            self.pre = max(0, self.pre - 1)
        if tag == "code":
            self.code = max(0, self.code - 1)
        if tag == "header":
            self.in_header = max(0, self.in_header - 1)
        if tag == "dl" and self.in_meta:
            self.in_meta -= 1
        if tag == "section" and self.section:
            self.sections.append(self.section)
            self.section = None
        if tag in BALANCED:
            self.depth[tag] -= 1
            if self.depth[tag] < 0 and tag not in self.closed_early:
                self.closed_early.add(tag)
                self.errors.append(f"</{tag}> closes something that was never opened (line {self.line()})")

    def handle_data(self, data):
        if self.in_raw == "title":
            self.title += data
            return
        if self.in_raw:
            return
        text = data.strip()
        if text and self.where in ("before", "head", "after-head"):
            self.errors.append(
                f"text outside any tag in <head> (line {self.line()}): \"{text[:70]}…\": "
                "usually a missing <style> or <script> tag, so the reader sees it as text")
        if not text or self.where != "body":
            return
        if self.pre and MERMAID.search(data):
            self.errors.append(f"Mermaid text in a code block (line {self.line()}): Mermaid doesn't render, draw an inline SVG")
        if self.pre or self.code or self.svg:
            return
        for rx, name in MARKDOWN:
            if rx.search(data):
                self.errors.append(f'Markdown left in the text (line {self.line()}): {name} in "{text[:60]}"; write HTML')
                break


def check_svgs(raw, errors):
    named = {k: v for k, v in html.entities.name2codepoint.items() if k not in ("lt", "gt", "amp", "quot", "apos")}
    for n, m in enumerate(re.finditer(r"<svg\b.*?</svg>", raw, re.S), 1):
        line = raw.count("\n", 0, m.start()) + 1
        src = re.sub(r"&([A-Za-z]+);", lambda e: f"&#{named[e.group(1)]};" if e.group(1) in named else e.group(0), m.group(0))
        try:
            root = ET.fromstring(src)
        except ET.ParseError as e:
            errors.append(f"diagram {n} (line {line}) is not valid SVG: {e}")
            continue
        if not root.get("viewBox"):
            errors.append(f"diagram {n} (line {line}) has no viewBox")
        if not root.get("width"):
            errors.append(f'diagram {n} (line {line}) has no width: set width="" to the viewBox width')


def find_browser():
    names = [os.environ.get("CHECK_PAGE_BROWSER", ""),
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"]
    for n in names:
        if n and Path(n).exists():
            return n
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"):
        if shutil.which(n):
            return shutil.which(n)
    return None


def render(path, errors, notes):
    browser = find_browser()
    if not browser:
        notes.append("no Chrome, Chromium or Edge found, so the page was not rendered; structure only")
        return
    url = Path(path).resolve().as_uri()
    shot = Path(path).resolve().with_name("check-page.png")
    with tempfile.TemporaryDirectory() as profile:
        common = ["--disable-gpu", "--no-first-run", "--no-default-browser-check", "--hide-scrollbars",
                  f"--user-data-dir={profile}", "--virtual-time-budget=5000"]
        try:
            dom, mode = "", "--headless=new"
            for mode in ("--headless=new", "--headless"):
                r = subprocess.run([browser, mode, *common, "--dump-dom", url],
                                   capture_output=True, text=True, timeout=90)
                dom = r.stdout
                if dom.strip():
                    break
            if not dom.strip():
                notes.append("the browser didn't open the page, so it was not rendered; structure only")
                return
            if not re.search(r'<html[^>]*data-ready="1"', dom):
                errors.append("rendered: the page's script didn't finish, so the sidebar wasn't built "
                              "(usually a broken tag, or an edit to the template's <script>)")
                return
            if not re.search(r'<nav class="toc"[^>]*>.*?<ol>', dom, re.S):
                errors.append("rendered: the sidebar is empty; every <section> needs an id and an <h2>")
                return
            subprocess.run([browser, mode, *common, f"--screenshot={shot}", "--window-size=1440,2200", url],
                           capture_output=True, timeout=90)
            if shot.exists():
                notes.append(f"rendered OK; look at the screenshot once before publishing: {shot}")
            else:
                notes.append("rendered OK, but the screenshot could not be saved")
        except (OSError, subprocess.SubprocessError) as e:
            notes.append(f"the page was not rendered ({e.__class__.__name__}); structure only")


def check(path, do_render=True):
    raw = open(path, encoding="utf-8").read()
    errors, notes = [], []
    if not raw.lstrip().lower().startswith("<!doctype html>"):
        errors.append("the file must start with <!DOCTYPE html>")
    tpl = TEMPLATE.read_text(encoding="utf-8") if TEMPLATE.exists() else ""
    p = PageCheck(template_classes(tpl) if tpl else set())
    p.feed(raw)
    p.close()
    errors += p.errors
    if p.style_open != 1 or p.style_close != 1:
        errors.append(f"expected exactly one <style> … </style>, found {p.style_open} opening and "
                      f"{p.style_close} closing tags: copy the template's <head> unchanged")
    if tpl:
        for part, a, b in zip(("<style>", "<script>", "the other <head> tags"), head_parts(raw), head_parts(tpl)):
            if a != b:
                errors.append(f"{part} differs from the template's: copy the template's <head> unchanged, "
                              "and change only <title> and the claude:search meta")
        for c, line in sorted(p.unknown.items(), key=lambda x: x[1]):
            errors.append(f'class "{c}" (line {line}) is not in the template: use the template\'s classes')
    else:
        notes.append(f"template not found at {TEMPLATE}, so the <head> and classes were not compared")
    if not p.title.strip():
        errors.append("<title> is missing or empty")
    if not p.search_meta:
        errors.append('<meta name="claude:search" content="…"> is missing or empty')
    low = raw.lower()
    for tag in ("<body", "</body>", "</html>"):
        if tag not in low:
            errors.append(f"{tag} is missing")
    for tag, d in p.depth.items():
        if d > 0:
            errors.append(f"{d} <{tag}> left unclosed")
    shell = {"nav.toc": '<nav class="toc" aria-label="Contents"></nav>', "main.paper": '<main class="paper">',
             "header": '<header class="doc-head">', "h1": "an <h1> in the header",
             "status": 'a status label (<span class="tag …">) in the header\'s <dl class="meta">'}
    for part, ok in p.shell.items():
        if not ok:
            errors.append(f"missing {shell[part]}: keep the template's page shell")
    for sid, has_h2, line in p.sections:
        if not sid:
            errors.append(f"<section> without an id (line {line}): the sidebar links to sections by id")
        if not has_h2:
            errors.append(f"<section> without an <h2> (line {line}): the sidebar uses it as the section's name")
    for line, has_head in p.table_head:
        if not has_head:
            errors.append(f"<table> without a <thead> (line {line}): phones use the header row to label cells")
    for target, line in p.links:
        if target not in p.ids:
            errors.append(f'link to "#{target}" (line {line}) points to no id on the page')
    seen = {}
    for key, line in p.reviews:
        if not re.fullmatch(r"[A-Za-z0-9-]+", key):
            errors.append(f'data-review="{key}" (line {line}): use only letters, digits and dashes')
        if key in seen:
            errors.append(f'data-review="{key}" is used twice (lines {seen[key]} and {line})')
        seen.setdefault(key, line)
    body = raw.split("<body", 1)[-1]
    for m in re.finditer(r"\{\{[^}]*\}\}", re.sub(r"<!--.*?-->", "", body, flags=re.S)):
        errors.append(f"placeholder left to fill: {m.group(0)[:60]}")
    check_svgs(raw, errors)
    if do_render and not errors:
        render(path, errors, notes)
    return errors, notes, raw.count("\n")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    problems, notes, lines = check(args[0], "--no-render" not in sys.argv)
    if problems:
        print(f"NOT READY TO PUBLISH: {len(problems)} problem(s) in {args[0]}:")
        for e in problems:
            print(f"  - {e}")
        sys.exit(1)
    print(f"OK ({lines} lines)")
    for n in notes:
        print(f"  - {n}")
