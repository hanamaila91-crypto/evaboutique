#!/usr/bin/env python3
"""Generate 1200x630 Open Graph PNG cards for the home page and every product.

The cards are rendered with an installed Chrome/Edge build so Arabic text is
shaped correctly. Run this after changing products or the site palette, then
run tools/build.py so the generated HTML points at the new PNG files.

Usage:
    python tools/make_og.py
    python tools/make_og.py --chrome "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe"
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import mimetypes
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
OUT = BASE / "assets" / "og"

CHROME_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/usr/bin/google-chrome"),
    Path("/usr/bin/chromium"),
    Path("/usr/bin/chromium-browser"),
]


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def find_browser(explicit: str | None) -> Path:
    if explicit:
        path = Path(explicit)
        if path.exists():
            return path
        raise SystemExit(f"لم يتم العثور على المتصفح: {explicit}")
    for candidate in CHROME_CANDIDATES:
        if candidate.exists():
            return candidate
    found = shutil.which("chrome") or shutil.which("chromium") or shutil.which("msedge")
    if found:
        return Path(found)
    raise SystemExit(
        "لم يتم العثور على Chrome أو Edge. ثبّتي أحدهما أو استخدمي --chrome للمسار الكامل."
    )


def image_data_uri(relative_path: str) -> str:
    if relative_path.startswith(("http://", "https://")):
        return relative_path
    path = BASE / relative_path.lstrip("/\\")
    if not path.exists():
        raise SystemExit(f"الصورة غير موجودة: {path}")
    mime, _ = mimetypes.guess_type(path.name)
    if not mime:
        mime = "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def money(value: int) -> str:
    return f"{value:,}"


def page_shell(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>{esc(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Almarai:wght@300;400;700&family=Cormorant+Garamond:wght@500;600&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; }}
  html, body {{ width: 1200px; height: 630px; margin: 0; overflow: hidden; }}
  body {{
    background:
      radial-gradient(900px 480px at 92% -12%, rgba(232, 205, 199, 0.75) 0%, transparent 62%),
      radial-gradient(760px 440px at -8% 18%, rgba(235, 222, 205, 0.8) 0%, transparent 58%),
      #faf7f2;
    color: #2c2226;
    font-family: "Almarai", "Segoe UI", Tahoma, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .card {{
    position: relative;
    width: 1200px;
    height: 630px;
    padding: 42px 58px 40px;
  }}
  .card::after {{
    content: "";
    position: absolute;
    inset: 20px;
    border: 1px solid #dccbc1;
    border-radius: 26px;
    pointer-events: none;
  }}
  .top {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 30px;
    height: 44px;
  }}
  .brand {{ color: #4a2833; line-height: 1; text-align: left; }}
  .brand b {{
    display: block;
    font-family: "Cormorant Garamond", Georgia, serif;
    font-size: 38px;
    font-weight: 600;
    letter-spacing: 0.2em;
    line-height: 0.9;
  }}
  .brand span {{
    display: block;
    margin-top: 8px;
    padding-left: 2px;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.38em;
  }}
  .eyebrow {{
    margin: 6px 0 0;
    color: #7c3e4b;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }}
  .content {{
    display: grid;
    grid-template-columns: 1fr 428px;
    gap: 52px;
    align-items: center;
    height: 500px;
    padding-top: 10px;
  }}
  .copy {{ padding-top: 12px; }}
  .kicker {{
    margin: 0 0 18px;
    color: #a98a5b;
    font-size: 17px;
    font-weight: 700;
    letter-spacing: 0.02em;
  }}
  h1 {{
    margin: 0;
    color: #2c2226;
    font-size: 62px;
    font-weight: 300;
    line-height: 1.24;
    letter-spacing: -0.01em;
  }}
  .desc {{
    max-width: 600px;
    margin: 24px 0 0;
    color: #6e5f63;
    font-size: 20px;
    font-weight: 400;
    line-height: 1.75;
  }}
  .price {{
    margin-top: 28px;
    color: #4a2833;
    font-size: 30px;
    font-weight: 700;
  }}
  .price span {{ font-size: 17px; font-weight: 400; color: #6e5f63; }}
  .cta {{
    display: inline-flex;
    align-items: center;
    gap: 14px;
    margin-top: 28px;
    padding: 15px 28px;
    border-radius: 999px;
    background: #4a2833;
    color: #fffdf9;
    font-size: 19px;
    font-weight: 700;
  }}
  .cta i {{ font-style: normal; font-size: 22px; line-height: 1; }}
  .meta {{
    margin-top: 22px;
    color: #6e5f63;
    font-size: 14px;
    letter-spacing: 0.01em;
  }}
  .media {{
    position: relative;
    height: 510px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .media::before {{
    content: "";
    position: absolute;
    inset: 10px -6px 4px 30px;
    border: 1px solid #cdb6ad;
    border-radius: 230px 230px 16px 16px;
  }}
  .arch {{
    position: relative;
    width: 398px;
    height: 492px;
    overflow: hidden;
    border-radius: 199px 199px 14px 14px;
    background: #f3ece5;
    box-shadow: 0 30px 70px -46px rgba(74, 40, 51, 0.55);
  }}
  .arch img {{ width: 100%; height: 100%; object-fit: cover; }}
  .badge {{
    position: absolute;
    inset-inline-start: 18px;
    bottom: 18px;
    padding: 8px 16px;
    border-radius: 999px;
    background: rgba(255, 253, 249, 0.94);
    color: #4a2833;
    font-size: 13px;
    font-weight: 700;
    box-shadow: 0 8px 18px -12px rgba(74, 40, 51, 0.6);
  }}
  .swatches {{ display: flex; gap: 8px; margin-top: 16px; }}
  .swatches span {{
    width: 15px; height: 15px; border-radius: 50%;
    border: 1px solid rgba(44, 34, 38, 0.16);
  }}
</style>
</head>
<body>
{body}
</body>
</html>
"""


def render_product(product: dict, site: dict) -> str:
    images = product.get("images") or []
    if images:
        src = image_data_uri(str(images[0]["src"]))
    else:
        src = image_data_uri(f"assets/products/{product['slug']}-1.svg")
    badge = product.get("badge") or ""
    badge_html = f'<span class="badge">{esc(badge)}</span>' if badge else ""
    colors = product.get("colors", [])
    swatches = "".join(
        f'<span style="background:{esc(color.get("hex", "#d8a7a3"))}"></span>'
        for color in colors[:4]
    )
    body = f"""<div class="card">
  <div class="top">
    <div class="brand"><b>EVA</b><span>BOUTIQUE</span></div>
    <p class="eyebrow">EVA Boutique — مجموعة مختارة</p>
  </div>
  <div class="content">
    <div class="copy">
      <p class="kicker">قطعة من مجموعة EVA</p>
      <h1>{esc(product['name'])}</h1>
      <p class="desc">{esc(product['shortDescription'])}</p>
      <div class="price">{money(int(product['price']))} <span>{esc(site['currency'])}</span></div>
      <div class="swatches" aria-hidden="true">{swatches}</div>
      <div class="cta"><span>احجزي قطعتك الآن</span><i>←</i></div>
      <p class="meta">حجز سهل • تأكيد سريع عبر الهاتف • دفع عند الاستلام</p>
    </div>
    <div class="media">
      <div class="arch"><img src="{src}" alt=""></div>
      {badge_html}
    </div>
  </div>
</div>"""
    return page_shell(product["name"], body)


def render_home(site: dict) -> str:
    body = f"""<div class="card">
  <div class="top">
    <div class="brand"><b>EVA</b><span>BOUTIQUE</span></div>
    <p class="eyebrow">مجموعة مختارة — كل قطعة لها صفحتها</p>
  </div>
  <div class="content">
    <div class="copy">
      <p class="kicker">EVA Boutique</p>
      <h1>أناقة هادئة…<br>تُشبهك.</h1>
      <p class="desc">قطع نسائية مختارة بعناية، بألوان ناعمة وتفاصيل مدروسة. اختاري قطعتك، احجزيها في دقيقة، وسنتواصل معك لتأكيد الطلب.</p>
      <div class="cta"><span>تسوّقي المجموعة</span><i>←</i></div>
      <p class="meta">حجز سهل • تأكيد سريع عبر الهاتف • شحن لكل المدن</p>
    </div>
    <div class="media">
      <div class="arch"><img src="{image_data_uri('assets/img/hero.svg')}" alt=""></div>
    </div>
  </div>
</div>"""
    return page_shell(site["storeName"], body)


def screenshot(browser: Path, html_path: Path, png_path: Path) -> None:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    if png_path.exists():
        png_path.unlink()
    command = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--window-size=1200,630",
        "--virtual-time-budget=4500",
        "--run-all-compositor-stages-before-draw",
        f"--screenshot={png_path}",
        html_path.as_uri(),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    if not png_path.exists():
        raise SystemExit(
            "فشل إنشاء الصورة:\n" + (result.stderr or result.stdout or "خطأ غير معروف")
        )


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()[:24]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return (0, 0)
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    return (width, height)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate EVA Open Graph images.")
    parser.add_argument("--chrome", help="Path to Chrome/Edge executable.")
    parser.add_argument("--keep-html", action="store_true", help="Keep generated HTML files.")
    args = parser.parse_args()

    site = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
    products = json.loads((DATA / "products.json").read_text(encoding="utf-8"))
    browser = find_browser(args.chrome)
    OUT.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="eva-og-"))
    try:
        jobs: list[tuple[str, str]] = [("og-home", render_home(site))]
        for product in products:
            jobs.append((str(product["slug"]), render_product(product, site)))

        for name, markup in jobs:
            html_path = work / f"{name}.html"
            html_path.write_text(markup, encoding="utf-8")
            png_path = OUT / f"{name}.png"
            screenshot(browser, html_path, png_path)
            width, height = png_size(png_path)
            if (width, height) != (1200, 630):
                print(f"تنبيه: {png_path.name} بمقاس {width}x{height} بدلاً من 1200x630.")
            print(f"تم: {png_path.relative_to(BASE)}")
    finally:
        if args.keep_html:
            print(f"ملفات HTML المؤقتة: {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)

    print(f"\nتم إنشاء {len(jobs)} صورة مشاركة في {OUT.relative_to(BASE)}.")
    print("شغّلي: python tools/build.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
