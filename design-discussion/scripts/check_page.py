#!/usr/bin/env python3
"""Check a design or review page before it is published.

Usage: python3 check_page.py <index.html>

Catches the mistakes that break a page for the reader: a missing or extra <style> tag
(the CSS then shows up as text at the top of the page), text loose in <head>, unclosed
sections, diagrams or tables, a missing title or search meta, and leftovers from the
template. Prints every problem and exits 1, or prints "OK" and exits 0.
"""
import sys
from html.parser import HTMLParser

BALANCED = ("section", "div", "svg", "table", "header", "figure", "ul", "ol", "details", "nav")


class PageCheck(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.errors, self.where = [], "before"   # before → head → body → after
        self.style_open = self.style_close = 0
        self.in_raw = None                        # "style" | "script" | "title"
        self.title = ""
        self.search_meta = False
        self.depth = {t: 0 for t in BALANCED}
        self.closed_early = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "head":
            self.where = "head"
        elif tag == "body":
            self.where = "body"
        elif tag == "style":
            self.style_open += 1
            if self.where != "head":
                self.errors.append("<style> is outside <head>")
        if tag in ("style", "script", "title"):
            self.in_raw = tag
        if tag == "meta" and a.get("name") == "claude:search" and a.get("content", "").strip():
            self.search_meta = True
        if "sample" in (a.get("class") or "").split():
            self.errors.append('template leftover: the "Sample design…" line (class="sample") is still there')
        if tag in BALANCED:
            self.depth[tag] += 1

    def handle_startendtag(self, tag, attrs):
        # <svg/>, <div/> and the like open and close at once; only look at the attributes
        if tag in BALANCED:
            self.depth[tag] -= 1
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if tag == "head":
            self.where = "after-head"
        elif tag == "body":
            self.where = "after"
        if tag == "style":
            self.style_close += 1
        if tag == self.in_raw:
            self.in_raw = None
        if tag in BALANCED:
            self.depth[tag] -= 1
            if self.depth[tag] < 0 and tag not in self.closed_early:
                self.closed_early.add(tag)
                self.errors.append(f"</{tag}> closes something that was never opened (line {self.getpos()[0]})")

    def handle_data(self, data):
        if self.in_raw == "title":
            self.title += data
            return
        if self.in_raw:
            return
        text = data.strip()
        if text and self.where in ("before", "head", "after-head"):
            self.errors.append(
                f"text outside any tag in <head> (line {self.getpos()[0]}): \"{text[:70]}…\" — "
                "usually a missing <style> or <script> tag, so the reader sees it as text")


def check(path):
    raw = open(path, encoding="utf-8").read()
    errors = []
    if not raw.lstrip().lower().startswith("<!doctype html>"):
        errors.append("the file must start with <!DOCTYPE html>")
    p = PageCheck()
    p.feed(raw)
    p.close()
    errors += p.errors
    if p.style_open != 1 or p.style_close != 1:
        errors.append(f"expected exactly one <style> … </style>, found {p.style_open} opening and "
                      f"{p.style_close} closing tags — copy the template's <head> unchanged")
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
    return errors


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    problems = check(sys.argv[1])
    if problems:
        print(f"NOT READY TO PUBLISH — {len(problems)} problem(s) in {sys.argv[1]}:")
        for e in problems:
            print(f"  - {e}")
        sys.exit(1)
    print("OK")
