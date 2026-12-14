#!/usr/bin/env python3
"""Create a clean, public-ready `dist/` folder for static hosting.

Only generated pages and public assets are copied. Source data, build tools,
and the Apps Script file stay out of the published site.

Usage:
    python tools/build.py
    python tools/package.py
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_FILES = [
    "index.html",
    "product.html",
    "404.html",
    "privacy.html",
    "accessibility.html",
    "robots.txt",
    "sitemap.xml",
    ".nojekyll",
    "_headers",
]

PUBLIC_DIRS = [
    "assets/css",
    "assets/js",
    "assets/img",
    "assets/og",
]


def copy_tree(source: Path, destination: Path) -> None:
    for item in source.rglob("*"):
        if not item.is_file():
            continue
        relative = item.relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a publishable dist folder.")
    parser.add_argument("--output", default="dist", help="Output folder (default: dist).")
    args = parser.parse_args()

    output = (BASE / args.output).resolve()
    if output == BASE:
        raise SystemExit("لا يمكن استخدام جذر المشروع نفسه كمجلد نشر.")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)

    copied: list[str] = []
    for name in ROOT_FILES:
        source = BASE / name
        if not source.exists():
            raise SystemExit(
                f"الملف {name} غير موجود. شغّلي python tools/build.py أولاً."
            )
        shutil.copy2(source, output / name)
        copied.append(name)

    for name in PUBLIC_DIRS:
        source = BASE / name
        if not source.exists():
            raise SystemExit(f"المجلد {name} غير موجود. شغّلي python tools/build.py أولاً.")
        copy_tree(source, output / name)
        copied.append(name.rstrip("/") + "/")

    for optional in ("CNAME", "favicon.ico"):
        source = BASE / optional
        if source.exists():
            shutil.copy2(source, output / optional)
            copied.append(optional)

    total = sum(path.stat().st_size for path in output.rglob("*") if path.is_file())
    print("تم تجهيز مجلد النشر:")
    print(f"  {output}")
    for name in copied:
        print(f"  - {name}")
    print(f"\nالحجم التقريبي: {total / 1024 / 1024:.1f} MB")
    print("ارفعي محتويات هذا المجلد إلى الاستضافة (وليس المشروع كاملاً).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
