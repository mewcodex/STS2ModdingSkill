"""Read Markdown sections by heading from this skill without loading unrelated chapters."""
import argparse
from pathlib import Path
import re

REF = Path(__file__).resolve().parents[1] / "references"


def section(text, wanted):
    headings = []
    lines = text.splitlines()
    fence = None
    for n, line in enumerate(lines):
        if fence:
            if line.startswith(fence):
                fence = None
            continue
        if line.startswith(("~~~", chr(96) * 3)):
            fence = line[:3]
            continue
        if match := re.match(r"^(#{1,6}) (.+)$", line):
            headings.append((n, len(match[1]), match[2]))
    if not wanted:
        return "\n".join(lines[i] for i, _, _ in headings)
    found = set()
    selected = set()
    for j, (start, level, name) in enumerate(headings):
        if name not in wanted:
            continue
        found.add(name)
        end = next((n for n, k, _ in headings[j+1:] if k <= level), len(lines))
        selected.update(range(start, end))
    if missing := set(wanted) - found:
        raise ValueError("无此标题，请先列目录 " + ", ".join(sorted(missing)))
    return "\n".join(lines[i] for i in sorted(selected)).strip()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("document", choices=sorted(p.stem for p in REF.glob("*.md")))
    cli.add_argument("headings", nargs="*")
    args = cli.parse_args()
    try:
        print(section((REF / (args.document+".md")).read_text(encoding="utf-8-sig"), args.headings))
    except ValueError as exc:
        cli.error(str(exc))
