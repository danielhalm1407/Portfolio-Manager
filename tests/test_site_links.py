"""Every link between the published pages lands on a page, and a heading, that exists.

The main put-hedging report links to individual headings in its three appendices. Those anchors
are generated from heading text, so rewording a heading in an appendix silently breaks the link;
this test names it instead. Reads the committed HTML only, so it needs no data and no network.
"""

import re

from portutils.utils.config import PROJECT_ROOT

DOCS = PROJECT_ROOT / "docs"


def _pages():
    return sorted([DOCS / "index.html", *DOCS.glob("*/index.html")])


def test_local_links_and_anchors_resolve():
    html = {p.resolve(): p.read_text(encoding="utf-8") for p in _pages()}
    ids = {p: set(re.findall(r'<h[1-6] id="([^"]+)"', text)) for p, text in html.items()}
    broken = []
    for page, text in html.items():
        for href in re.findall(r'<a href="([^"]+)"', text):
            if href.startswith(("http://", "https://", "mailto:")):
                continue
            path, _, anchor = href.partition("#")
            target = (page.parent / path).resolve() if path else page
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                broken.append(f"{page.parent.name}: {href} (no such file)")
            elif anchor and anchor not in ids.get(target, set()):
                broken.append(f"{page.parent.name}: {href} (no such heading)")
    assert not broken, "\n".join(broken)
