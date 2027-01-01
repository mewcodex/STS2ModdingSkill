"""Check the portable skill's local Markdown links and topic discovery offline."""
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "sts2modding"
ENTRY = SKILL / "SKILL.md"


def slug(title):
    return "".join(c for c in title.strip().lower()
                   if c.isalnum() or c in " _-").replace(" ", "-")


def anchors(text):
    headings = re.findall(r"^#{1,6} +(.+)$", text, re.MULTILINE)
    return {slug(h) for h in headings} | set(re.findall(r'<a id="([^"]+)"', text))


class NavigationTests(unittest.TestCase):
    def test_local_links_and_reachable_topics(self):
        pages = {p: p.read_text(encoding="utf-8") for p in
                 [ROOT / "README.md", *SKILL.rglob("*.md")]}
        links = {p: set() for p in pages}
        targets = {p: anchors(text) for p, text in pages.items()}
        for page, text in pages.items():
            for href in re.findall(r"\]\(([^)]+)\)", text):
                url = urlsplit(href.strip("<>"))
                if url.scheme or url.netloc:
                    continue
                path = (page.parent / unquote(url.path)).resolve() if url.path else page
                with self.subTest(page=page.name, href=href):
                    if page.is_relative_to(SKILL):
                        self.assertTrue(path.is_relative_to(SKILL), "link leaves the skill")
                    self.assertTrue(path.exists(), "missing local target")
                    if url.fragment:
                        self.assertIn(unquote(url.fragment), targets[path])
                    if path in pages:
                        links[page].add(path)

        seen = set()
        pending = [ENTRY]
        while pending:
            page = pending.pop()
            if page not in seen:
                seen.add(page)
                pending.extend(links[page])
        unreachable = set((SKILL / "references").rglob("*.md")) - seen
        self.assertFalse(unreachable, f"No path from SKILL.md to {unreachable}")
