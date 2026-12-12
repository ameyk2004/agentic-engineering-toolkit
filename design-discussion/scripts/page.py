#!/usr/bin/env python3
"""Build a page from its template and a body file, so the AI never reads or writes the CSS.

Usage: python3 page.py <template.html> <dir>/body.html [--title "…"] [--search "…"]

body.html holds only what goes inside <main>. This writes <dir>/index.html: the template's
<head>, sidebar and <main> tag, with body.html inside. --title and --search are needed on the
first build; they are saved in <dir>/page.json and reused after that.
"""
import html
import json
import re
import sys
from pathlib import Path


def main():
    args, opts, it = [], {}, iter(sys.argv[1:])
    for a in it:
        if a in ("--title", "--search"):
            opts[a[2:]] = next(it, "")
        else:
            args.append(a)
    if len(args) != 2:
        sys.exit(__doc__)
    template, body_path = Path(args[0]), Path(args[1])
    saved_path = body_path.with_name("page.json")
    saved = json.loads(saved_path.read_text()) if saved_path.exists() else {}
    saved.update({k: v for k, v in opts.items() if v})
    if not saved.get("title") or not saved.get("search"):
        sys.exit("first build: pass --title and --search")
    page = template.read_text(encoding="utf-8")
    body = body_path.read_text(encoding="utf-8").strip("\n")
    m = re.search(r"(<main\b[^>]*>)(.*?)(</main>)", page, re.S)
    if not m:
        sys.exit(f"no <main> in {template}")
    page = page[:m.start(2)] + "\n" + body + "\n" + page[m.end(2):]
    page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(saved['title'], quote=False)}</title>", page, count=1, flags=re.S)
    page = re.sub(r'<meta name="claude:search" content="[^"]*">',
                  lambda _: f'<meta name="claude:search" content="{html.escape(saved["search"])}">', page, count=1)
    out = body_path.with_name("index.html")
    out.write_text(page, encoding="utf-8")
    saved_path.write_text(json.dumps(saved, indent=1))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
