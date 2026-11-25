"""Static check: every DOM id referenced from JS must exist somewhere.

Ids may be defined in Jinja templates or created dynamically by JS itself.
Run:  python scripts/check_dom_ids.py
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS_DIR = ROOT / "static" / "js"
TPL_DIR = ROOT / "templates"

ID_PATTERN = re.compile(r"""id=["'`]([A-Za-z0-9_-]+)["'`]""")
DYN_ID_PATTERN = re.compile(r"""\.id\s*=\s*["']([A-Za-z0-9_-]+)["']""")
GET_BY_ID = re.compile(r"""getElementById\(["']([A-Za-z0-9_-]+)["']\)""")
QUERY_HASH = re.compile(r"""querySelector\(["']#([A-Za-z0-9_-]+)""")


def main() -> int:
    defined = set()

    for path in TPL_DIR.glob("*.html"):
        text = path.read_text(encoding="utf-8")
        defined |= set(ID_PATTERN.findall(text))
        defined |= set(DYN_ID_PATTERN.findall(text))

    js_sources = {}
    for path in JS_DIR.glob("*.js"):
        if path.name == "chart.umd.js":
            continue
        src = path.read_text(encoding="utf-8")
        js_sources[path.name] = src
        defined |= set(ID_PATTERN.findall(src))
        defined |= set(DYN_ID_PATTERN.findall(src))

    missing = []
    for name, src in sorted(js_sources.items()):
        refs = set(GET_BY_ID.findall(src)) | set(QUERY_HASH.findall(src))
        for ref in sorted(refs):
            if ref not in defined:
                missing.append(f"{name}: #{ref}")

    if missing:
        print("MISSING DOM IDs:")
        for item in missing:
            print("  ", item)
        return 1

    total = sum(
        len(set(GET_BY_ID.findall(s)) | set(QUERY_HASH.findall(s)))
        for s in js_sources.values()
    )
    print(f"OK - {total} DOM id references resolve across "
          f"{len(js_sources)} scripts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
