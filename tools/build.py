#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
EVA Boutique static site generator.

Usage:
    python tools/build.py

Reads data/site.json + data/products.json, then writes:
    index.html
    products/<slug>/index.html
    privacy.html, accessibility.html, 404.html
    assets/js/config.js
    assets/img/*.svg
    assets/products/*.svg
    sitemap.xml, robots.txt

No third-party dependencies.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit  # noqa: F401

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"
SRC = BASE / "src"
ASSETS = BASE / "assets"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

AVAILABILITY = {
    "in_stock": {
        "label": "متوفر",
        "note": "جاهز للحجز — سنؤكد التوفر والمقاس عند التواصل.",
        "schema": "https://schema.org/InStock",
    },
    "low_stock": {
        "label": "كمية محدودة",
        "note": "الكمية المتاحة محدودة. احجزي مبكراً لضمان قطعتك.",
        "schema": "https://schema.org/LimitedAvailability",
    },
    "sold_out": {
        "label": "غير متوفر حالياً",
        "note": "هذه القطعة غير متوفرة حالياً. تواصلي معنا لمعرفة موعد توفرها.",
        "schema": "https://schema.org/OutOfStock",
    },
}

CITIES = [
    "طرابلس",
    "بنغازي",
    "مصراتة",
    "البيضاء",
    "الخمس",
    "الزاوية",
    "زليتن",
    "أجدابيا",
    "طبرق",
    "سبها",
    "درنة",
    "سرت",
    "صبراتة",
    "زواره",
    "كاباو",
    "غريان",
    "ترهونة",
    "بني وليد",
    "يفرن",
    "نالوت",
    "جادو",
    "غات",
]

AR_MONTHS = [
    "يناير",
    "فبراير",
    "مارس",
    "أبريل",
    "مايو",
    "يونيو",
    "يوليو",
    "أغسطس",
    "سبتمبر",
    "أكتوبر",
    "نوفمبر",
    "ديسمبر",
]


class BuildError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def load_json(path: Path) -> object:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise BuildError(f"الملف غير موجود: {path}") from exc
    except json.JSONDecodeError as exc:
        raise BuildError(f"صيغة JSON غير صحيحة في {path}: {exc}") from exc


def write_text(relative: str, content: str) -> None:
    path = BASE / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")


def fill(template: str, values: dict[str, object]) -> str:
    text = template
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", str(value))
    left = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", text)))
    if left:
        raise BuildError(f"قوالب غير مكتملة، رموز متبقية: {', '.join(left)}")
    return text


def money(value: int) -> str:
    return f"{value:,}"


def absolute_url(base_url: str, path: str) -> str:
    if re.match(r"^https?://", path):
        return path
    return base_url.rstrip("/") + "/" + path.lstrip("/")


def site_root_path(site: dict) -> str:
    path = urlsplit(str(site["baseUrl"])).path.strip("/")
    return f"/{path}/" if path else "/"


def static_src(path: str, root: str) -> str:
    if re.match(r"^https?://", path):
        return path
    return root + path.lstrip("/")


def phone_href(site: dict) -> str:
    number = re.sub(r"\D", "", str(site.get("phoneDisplay", "")))
    if not number:
        return ""
    return "tel:" + number


def display_url(url: str) -> str:
    return re.sub(r"^https?://(www\.)?", "", str(url)).rstrip("/")


def availability_meta(key: str) -> dict[str, str]:
    return AVAILABILITY[key]


def arabic_date(value: dt.date) -> str:
    return f"{value.day} {AR_MONTHS[value.month - 1]} {value.year}"


def validate_site(site: dict) -> None:
    required = [
        "storeName",
        "tagline",
        "description",
        "baseUrl",
        "currency",
        "currencyCode",
        "locale",
    ]
    for key in required:
        if not site.get(key):
            raise BuildError(f"data/site.json: الحقل «{key}» مطلوب.")
    if not re.match(r"^https?://", str(site["baseUrl"])):
        raise BuildError("data/site.json: baseUrl يجب أن يبدأ بـ https://")
    endpoint = str(site.get("bookingEndpoint", "")).strip()
    if endpoint and not re.match(r"^https://", endpoint):
        raise BuildError("bookingEndpoint يجب أن يبدأ بـ https://")


def resolve_booking_config(site: dict) -> None:
    """Apply deployment endpoints from the environment or site data safely."""
    endpoint = str(os.environ.get("BOOKING_ENDPOINT", "")).strip()
    if endpoint:
        site["bookingEndpoint"] = endpoint
        site["demoMode"] = False
    catalog = str(os.environ.get("CATALOG_ENDPOINT", "")).strip()
    if catalog:
        site["catalogEndpoint"] = catalog
    if not site.get("catalogEndpoint"):
        site["catalogEndpoint"] = site.get("bookingEndpoint", "")


def validate_products(products: list[dict], site: dict) -> None:
    seen: set[str] = set()
    max_quantity = int(site.get("maxQuantity", 10))
    for index, product in enumerate(products, start=1):
        label = f"المنتج رقم {index}"
        for key in ("slug", "name", "price", "shortDescription", "sizes", "availability", "sku"):
            if product.get(key) in (None, "", []):
                raise BuildError(f"{label}: الحقل «{key}» مطلوب.")
        slug = str(product["slug"])
        if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", slug):
            raise BuildError(f"{label}: slug يجب أن يحتوي حروفاً إنجليزية صغيرة وأرقاماً وشرطات فقط.")
        if slug in seen:
            raise BuildError(f"{label}: slug مكرر «{slug}».")
        seen.add(slug)
        if not isinstance(product["price"], (int, float)) or product["price"] <= 0:
            raise BuildError(f"{label}: السعر يجب أن يكون رقماً أكبر من صفر.")
        if not isinstance(product["sizes"], list) or not product["sizes"]:
            raise BuildError(f"{label}: يجب إضافة مقاس واحد على الأقل.")
        if product["availability"] not in AVAILABILITY:
            raise BuildError(f"{label}: حالة التوفر يجب أن تكون in_stock أو low_stock أو sold_out.")
        for color in product.get("colors", []):
            if not color.get("name") or not re.match(r"^#[0-9a-fA-F]{6}$", str(color.get("hex", ""))):
                raise BuildError(f"{label}: كل لون يحتاج name و hex بصيغة #RRGGBB.")
        if "art" in product:
            for key in ("bg", "bg2", "arch", "fabric", "accent"):
                if not re.match(r"^#[0-9a-fA-F]{6}$", str(product["art"].get(key, ""))):
                    raise BuildError(f"{label}: art.{key} يجب أن يكون لوناً بصيغة #RRGGBB.")
        if product.get("images"):
            for image in product["images"]:
                if not image.get("src"):
                    raise BuildError(f"{label}: كل صورة تحتاج src.")
                if not image.get("alt"):
                    raise BuildError(f"{label}: كل صورة تحتاج نصاً بديلاً alt.")
    if max_quantity < 1:
        raise BuildError("data/site.json: maxQuantity يجب أن يكون 1 على الأقل.")


# ---------------------------------------------------------------------------
# Shared chrome
# ---------------------------------------------------------------------------


def render_header(site: dict, root: str, active: str = "") -> str:
    store = esc(site["storeName"])
    home_current = ' aria-current="page"' if active == "home" else ""
    announcement = ""
    if site.get("announcement"):
        announcement = (
            '<div class="announcement" role="region" aria-label="إعلان المتجر">'
            f"<p>{esc(site['announcement'])}</p></div>"
        )

    demo = ""
    if site.get("demoMode"):
        demo = (
            '<div class="demo-notice" role="note">'
            "وضع العرض التجريبي — الأسعار وبيانات التواصل للعرض فقط."
            "</div>"
        )

    return f"""<a class="skip-link" href="#main">تجاوز إلى المحتوى الرئيسي</a>
{announcement}
{demo}
<header class="site-header">
  <div class="container header-inner">
    <a class="brand" href="{root}index.html" aria-label="{store} — الصفحة الرئيسية">
      <img class="brand-logo" src="{root}assets/img/facebook-profile.jpg" alt="" width="48" height="48">
      <span class="brand-copy">
        <span class="brand-mark" aria-hidden="true">بوتيك ايڤا</span>
        <span class="brand-sub" aria-hidden="true">EVA BOUTIQUE</span>
      </span>
    </a>
    <nav class="main-nav" aria-label="التنقل الرئيسي">
      <a href="{root}index.html"{home_current}>الرئيسية</a>
      <a href="{root}index.html#products">المنتجات</a>
      <a href="{root}index.html#contact">تواصلي معنا</a>
    </nav>
  </div>
</header>"""


def render_footer(site: dict, root: str) -> str:
    store = esc(site["storeName"])
    tagline = esc(site.get("tagline", ""))
    year = dt.date.today().year
    contact_items: list[str] = []

    phone_link = phone_href(site)
    if phone_link:
        contact_items.append(
            f'<li><a href="{esc(phone_link)}" dir="ltr">{esc(site.get("phoneDisplay", ""))}</a></li>'
        )
    if site.get("facebook"):
        contact_items.append(
            f'<li><a href="{esc(site["facebook"])}">فيسبوك</a></li>'
        )

    return f"""<footer class="site-footer">
  <div class="container">
    <div class="footer-grid">
      <div class="footer-brand">
        <a class="brand" href="{root}index.html" aria-label="{store} — الصفحة الرئيسية">
          <img class="brand-logo" src="{root}assets/img/facebook-profile.jpg" alt="" width="48" height="48">
          <span class="brand-copy">
            <span class="brand-mark" aria-hidden="true">بوتيك ايڤا</span>
            <span class="brand-sub" aria-hidden="true">EVA BOUTIQUE</span>
          </span>
        </a>
        <p>{tagline}</p>
      </div>
      <nav class="footer-nav" aria-labelledby="footer-nav-title">
        <h2 id="footer-nav-title">روابط سريعة</h2>
        <ul>
          <li><a href="{root}index.html#products">المنتجات</a></li>
          <li><a href="{root}index.html#contact">تواصلي معنا</a></li>
          <li><a href="{root}privacy.html">سياسة الخصوصية</a></li>
          <li><a href="{root}accessibility.html">إمكانية الوصول</a></li>
        </ul>
      </nav>
      <div class="footer-contact">
        <h2>تابعينا وتواصلي</h2>
        <ul>
          {''.join(contact_items)}
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <p>© {year} {store}. جميع الحقوق محفوظة.</p>
      <p>الأسعار بـ{esc(site.get("currencyName", site["currency"]))} — جميع الطلبات حجوزات تُؤكد هاتفياً.</p>
    </div>
  </div>
</footer>"""


def render_contact_cards(site: dict) -> str:
    cards: list[str] = []
    if site.get("facebook"):
        cards.append(
            f"""<a class="contact-card" href="{esc(site["facebook"])}">
  <span>
    <span class="contact-card-label">فيسبوك — للاستفسار</span>
    <span class="contact-card-value" dir="ltr">{esc(display_url(site["facebook"]))}</span>
  </span>
  <span class="contact-card-arrow" aria-hidden="true">↗</span>
</a>"""
        )
    phone_link = phone_href(site)
    if phone_link:
        cards.append(
            f"""<a class="contact-card" href="{esc(phone_link)}">
  <span>
    <span class="contact-card-label">اتصال هاتفي</span>
    <span class="contact-card-value" dir="ltr">{esc(site.get("phoneDisplay", ""))}</span>
  </span>
  <span class="contact-card-arrow" aria-hidden="true">↗</span>
</a>"""
        )
    return "\n".join(cards)


# ---------------------------------------------------------------------------
# Product imagery (generated SVG placeholders — replace with real photos)
# ---------------------------------------------------------------------------


def art_svg(product: dict, variant: int) -> str:
    art = product.get("art") or {
        "bg": "#F3E4E0",
        "bg2": "#EAD3CE",
        "arch": "#E3C6C0",
        "fabric": "#C98F8A",
        "accent": "#8F5B5E",
    }
    bg = art["bg"]
    bg2 = art["bg2"]
    arch = art["arch"]
    fabric = art["fabric"]
    accent = art["accent"]
    uid = re.sub(r"[^a-z0-9-]", "", f"{product['slug']}-{variant}")
    motif_index = int(art.get("motif", 1)) % 6 or 6
    title = esc(f"صورة توضيحية لمنتج {product['name']}")
    scale = "translate(-125 -70) scale(1.3)" if variant == 2 else "translate(0 0)"

    if motif_index == 1:
        motif = f"""
    <g fill="none" stroke="url(#fabric-{uid})" stroke-linecap="round">
      <path d="M352 225 C 250 380 430 500 320 665 C 275 733 315 790 405 858" stroke-width="96" opacity=".9"/>
      <path d="M410 220 C 325 390 492 500 392 660 C 348 730 382 795 462 852" stroke-width="28" opacity=".55"/>
      <path d="M302 245 C 220 400 390 510 290 680" stroke-width="10" opacity=".5"/>
    </g>
    <circle cx="590" cy="300" r="72" fill="none" stroke="{accent}" stroke-width="1.4" opacity=".55"/>
    <circle cx="590" cy="300" r="34" fill="{accent}" opacity=".16"/>"""
    elif motif_index == 2:
        pleats = "\n".join(
            f'      <line x1="{215 + i * 31}" y1="700" x2="{215 + i * 31}" y2="870" />'
            for i in range(13)
        )
        motif = f"""
    <g fill="none" stroke="url(#fabric-{uid})" stroke-linecap="round">
      <path d="M175 690 C 315 550 505 585 642 395" stroke-width="132" opacity=".82"/>
      <path d="M188 724 C 330 592 520 620 656 430" stroke-width="2.5" opacity=".9"/>
    </g>
    <g stroke="{accent}" stroke-width="1.2" opacity=".32">
{pleats}
    </g>
    <circle cx="252" cy="350" r="48" fill="{accent}" opacity=".16"/>"""
    elif motif_index == 3:
        motif = f"""
    <circle cx="312" cy="520" r="152" fill="url(#fabric-{uid})" opacity=".55"/>
    <circle cx="508" cy="608" r="192" fill="none" stroke="{accent}" stroke-width="1.5" opacity=".5"/>
    <path d="M205 764 C 340 692 472 692 602 764" fill="none" stroke="{fabric}" stroke-width="58" opacity=".45" stroke-linecap="round"/>
    <rect x="247" y="265" width="306" height="438" rx="153" fill="none" stroke="{accent}" stroke-width="1.2" opacity=".32"/>"""
    elif motif_index == 4:
        blob = "M258 360 C 170 495 275 635 410 650 C 555 667 645 535 580 415 C 528 320 362 270 258 360 Z"
        motif = f"""
    <path d="{blob}" fill="url(#fabric-{uid})" opacity=".6"/>
    <path d="{blob}" fill="none" stroke="{accent}" stroke-width="1.5" opacity=".55"/>
    <path d="M300 500 C 370 430 460 472 520 380" fill="none" stroke="{accent}" stroke-width="2" opacity=".4"/>
    <circle cx="596" cy="710" r="64" fill="{accent}" opacity=".14"/>
    <circle cx="232" cy="706" r="34" fill="none" stroke="{accent}" stroke-width="1.2" opacity=".35"/>"""
    elif motif_index == 5:
        dots = []
        for row in range(9):
            for col in range(6):
                opacity = 0.28 + ((row + col) % 4) * 0.09
                dots.append(
                    f'<circle cx="{252 + col * 56}" cy="{300 + row * 47}" r="2.3" opacity="{opacity:.2f}"/>'
                )
        motif = f"""
    <g fill="{accent}">
      {''.join(dots)}
    </g>
    <g fill="none" stroke="url(#fabric-{uid})" stroke-linecap="round">
      <path d="M348 220 C 268 390 444 500 342 668 C 300 738 340 800 430 862" stroke-width="72" opacity=".72"/>
      <path d="M398 220 C 330 390 490 505 392 672" stroke-width="2.2" opacity=".55"/>
    </g>
    <circle cx="570" cy="690" r="76" fill="none" stroke="{accent}" stroke-width="1.4" opacity=".42"/>"""
    else:
        pleats = []
        for i in range(13):
            x_end = 165 + i * 38
            pleats.append(
                f'<line x1="400" y1="342" x2="{x_end}" y2="866" stroke-width="{9 if i % 2 == 0 else 6}" opacity="{0.62 if i % 2 == 0 else 0.42}"/>'
            )
        motif = f"""
    <g stroke="url(#fabric-{uid})" stroke-linecap="round">
      {''.join(pleats)}
    </g>
    <circle cx="400" cy="330" r="24" fill="{accent}" opacity=".5"/>
    <path d="M190 878 C 330 826 470 826 610 878" fill="none" stroke="{accent}" stroke-width="1.5" opacity=".4"/>"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1000" role="img" aria-labelledby="title-{uid}">
  <title id="title-{uid}">{title}</title>
  <defs>
    <linearGradient id="bg-{uid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{bg2}"/>
      <stop offset="1" stop-color="{bg}"/>
    </linearGradient>
    <linearGradient id="fabric-{uid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{fabric}"/>
      <stop offset="1" stop-color="{accent}"/>
    </linearGradient>
    <clipPath id="clip-{uid}"><rect width="800" height="1000"/></clipPath>
    <filter id="grain-{uid}">
      <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" stitchTiles="stitch"/>
      <feColorMatrix type="saturate" values="0"/>
    </filter>
  </defs>
  <g clip-path="url(#clip-{uid})">
    <g transform="{scale}">
      <rect width="800" height="1000" fill="url(#bg-{uid})"/>
      <circle cx="710" cy="155" r="190" fill="{bg2}" opacity=".55"/>
      <path d="M130 792 V350 a270 270 0 0 1 540 0 V792 Z" fill="{arch}" opacity=".82"/>
      <path d="M170 790 V366 a230 230 0 0 1 460 0 V790 Z" fill="none" stroke="{accent}" stroke-width="1" opacity=".3"/>
      {motif}
    </g>
    <rect width="800" height="1000" filter="url(#grain-{uid})" opacity=".055" style="mix-blend-mode:multiply"/>
  </g>
  <rect x="27" y="27" width="746" height="946" fill="none" stroke="{accent}" stroke-width="1" opacity=".22"/>
  <g font-family="Georgia, 'Times New Roman', serif">
    <text x="60" y="74" fill="{accent}" font-size="27" letter-spacing="7">EVA</text>
    <text x="60" y="94" fill="{accent}" font-size="8" letter-spacing="4.2">BOUTIQUE</text>
    <text x="740" y="74" fill="{accent}" font-size="10" letter-spacing="2.5" text-anchor="end">0{variant}</text>
    <line x1="60" y1="111" x2="176" y2="111" stroke="{accent}" stroke-width="1" opacity=".36"/>
    <text x="60" y="955" fill="{accent}" font-size="8" letter-spacing="3.2">EVA BOUTIQUE</text>
    <text x="740" y="955" fill="{accent}" font-size="8" letter-spacing="2.4" text-anchor="end">0{variant} / 02</text>
  </g>
</svg>
"""


def hero_svg() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1200" role="img" aria-labelledby="hero-art-title">
  <title id="hero-art-title">لوحة تجريدية بألوان وردية ورمادية هادئة تعبّر عن هوية EVA Boutique</title>
  <defs>
    <linearGradient id="hero-bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#F7F0E9"/>
      <stop offset="1" stop-color="#EEDDD7"/>
    </linearGradient>
    <linearGradient id="hero-rose" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#C98F94"/>
      <stop offset="1" stop-color="#8F555F"/>
    </linearGradient>
    <linearGradient id="hero-sand" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#D9C3AC"/>
      <stop offset="1" stop-color="#AC8E74"/>
    </linearGradient>
    <clipPath id="hero-clip"><rect width="1000" height="1200"/></clipPath>
    <filter id="hero-grain">
      <feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" stitchTiles="stitch"/>
      <feColorMatrix type="saturate" values="0"/>
    </filter>
  </defs>
  <g clip-path="url(#hero-clip)">
    <rect width="1000" height="1200" fill="url(#hero-bg)"/>
    <circle cx="820" cy="260" r="255" fill="#EAD6D0" opacity=".75"/>
    <circle cx="170" cy="960" r="190" fill="#E3D4C3" opacity=".55"/>
    <path d="M115 1000 V500 a385 385 0 0 1 770 0 V1000 Z" fill="#E5D3C6" opacity=".85"/>
    <path d="M205 1000 V520 a295 295 0 0 1 590 0 V1000 Z" fill="#DDBCB8" opacity=".6"/>
    <g fill="none" stroke="url(#hero-rose)" stroke-linecap="round">
      <path d="M470 280 C 270 500 650 650 430 850 C 340 930 430 1010 590 1080" stroke-width="155" opacity=".9"/>
      <path d="M560 260 C 390 500 760 650 550 855 C 480 930 550 1010 690 1075" stroke-width="38" opacity=".45"/>
      <path d="M380 300 C 230 520 560 690 350 900" stroke-width="7" opacity=".5"/>
    </g>
    <g fill="none" stroke="url(#hero-sand)" stroke-linecap="round">
      <path d="M690 330 C 800 470 690 590 780 740" stroke-width="26" opacity=".55"/>
      <path d="M250 380 C 170 500 260 610 190 730" stroke-width="14" opacity=".45"/>
    </g>
    <circle cx="735" cy="830" r="120" fill="none" stroke="#8F5B5E" stroke-width="1.4" opacity=".35"/>
    <circle cx="735" cy="830" r="72" fill="#8F5B5E" opacity=".08"/>
    <rect width="1000" height="1200" filter="url(#hero-grain)" opacity=".05" style="mix-blend-mode:multiply"/>
  </g>
  <rect x="34" y="34" width="932" height="1132" fill="none" stroke="#8F5B5E" stroke-width="1" opacity=".25"/>
  <g font-family="Georgia, 'Times New Roman', serif" fill="#6E434C">
    <text x="78" y="105" font-size="34" letter-spacing="9">EVA</text>
    <text x="78" y="130" font-size="9.5" letter-spacing="5.4">BOUTIQUE</text>
    <line x1="78" y1="150" x2="225" y2="150" stroke="#8F5B5E" stroke-width="1" opacity=".4"/>
    <text x="78" y="1145" font-size="9" letter-spacing="4">EVA BOUTIQUE — SELECTED PIECES</text>
    <text x="922" y="1145" font-size="9" letter-spacing="3" text-anchor="end">TRIPOLI</text>
  </g>
</svg>
"""


def favicon_svg() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="EVA Boutique">
  <rect width="64" height="64" rx="14" fill="#4A2833"/>
  <text x="32" y="44" text-anchor="middle" font-family="Georgia, 'Times New Roman', serif" font-size="32" fill="#FAF7F2">E</text>
</svg>
"""


# ---------------------------------------------------------------------------
# JSON-LD
# ---------------------------------------------------------------------------


def json_script(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")
    return '<script type="application/ld+json">\n' + payload + "\n</script>"


def organization_json(site: dict) -> str:
    base = str(site["baseUrl"]).rstrip("/")
    same_as = [url for url in (site.get("facebook"),) if url]
    org = {
        "@type": "Organization",
        "@id": base + "/#organization",
        "name": site["storeName"],
        "url": base + "/",
        "logo": base + "/assets/img/facebook-profile.jpg",
        "description": site["description"],
    }
    if same_as:
        org["sameAs"] = same_as
    if site.get("phoneDisplay"):
        org["contactPoint"] = {
            "@type": "ContactPoint",
            "contactType": "customer service",
            "availableLanguage": ["ar"],
            "telephone": site["phoneDisplay"],
        }
    website = {
        "@type": "WebSite",
        "@id": base + "/#website",
        "url": base + "/",
        "name": site["storeName"],
        "description": site["description"],
        "inLanguage": "ar",
        "publisher": {"@id": base + "/#organization"},
    }
    return json_script({"@context": "https://schema.org", "@graph": [org, website]})


def product_json(product: dict, site: dict, product_url: str, image_urls: list[str]) -> str:
    availability = availability_meta(product["availability"])
    offer = {
        "@type": "Offer",
        "url": product_url,
        "priceCurrency": site["currencyCode"],
        "price": str(product["price"]),
        "availability": availability["schema"],
        "itemCondition": "https://schema.org/NewCondition",
        "seller": {"@type": "Organization", "name": site["storeName"]},
    }
    product_ld = {
        "@type": "Product",
        "@id": product_url + "#product",
        "name": product["name"],
        "description": product["shortDescription"],
        "image": image_urls,
        "sku": product["sku"],
        "category": "ملابس نسائية",
        "brand": {"@type": "Brand", "name": site["storeName"]},
        "offers": offer,
        "url": product_url,
    }
    breadcrumb = {
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": 1,
                "name": "الرئيسية",
                "item": str(site["baseUrl"]).rstrip("/") + "/",
            },
            {
                "@type": "ListItem",
                "position": 2,
                "name": "المنتجات",
                "item": str(site["baseUrl"]).rstrip("/") + "/#products",
            },
            {
                "@type": "ListItem",
                "position": 3,
                "name": product["name"],
                "item": product_url,
            },
        ],
    }
    return json_script({"@context": "https://schema.org", "@graph": [product_ld, breadcrumb]})


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------


def product_images(product: dict) -> list[dict[str, str]]:
    if product.get("images"):
        return [
            {"src": str(image["src"]), "alt": str(image["alt"])}
            for image in product["images"]
        ]
    base_alt = f"صورة توضيحية لمنتج {product['name']}"
    color_name = product.get("colors", [{}])[0].get("name", "")
    return [
        {
            "src": f"assets/products/{product['slug']}-1.svg",
            "alt": f"{base_alt} — لقطة كاملة" + (f" بلون {color_name}" if color_name else ""),
        },
        {
            "src": f"assets/products/{product['slug']}-2.svg",
            "alt": f"{base_alt} — تفصيل الخامة واللون",
        },
    ]


def product_og(product: dict, site: dict, images: list[dict[str, str]]) -> str:
    candidate = f"assets/og/{product['slug']}.png"
    if (BASE / candidate).exists():
        return absolute_url(str(site["baseUrl"]), candidate)
    if product.get("ogImage"):
        return absolute_url(str(site["baseUrl"]), str(product["ogImage"]))
    return absolute_url(str(site["baseUrl"]), images[0]["src"])


def render_product_card(product: dict, site: dict) -> str:
    images = product_images(product)
    meta = availability_meta(product["availability"])
    badge_text = str(product.get("badge", "")).strip()
    badge = f'<span class="badge">{esc(badge_text)}</span>' if badge_text else ""
    media_label = f"عرض تفاصيل {product['name']}"
    if badge_text:
        media_label += f" — {badge_text}"
    price = money(int(product["price"]))
    return f"""<article class="product-card">
  <a class="product-media" href="products/{product['slug']}/" aria-label="{esc(media_label)}">
    <img src="{esc(images[0]['src'])}" alt="{esc(images[0]['alt'])}" width="800" height="1000" loading="lazy" decoding="async">
    {badge}
  </a>
  <div class="product-body">
    <p class="stock stock--{product['availability']}"><span class="stock-dot" aria-hidden="true"></span>{meta['label']}</p>
    <h3><a href="products/{product['slug']}/">{esc(product['name'])}</a></h3>
    <p class="price">{price} <span>{esc(site['currency'])}</span></p>
    <a class="btn btn-outline" href="products/{product['slug']}/">عرض التفاصيل<span class="visually-hidden"> — {esc(product['name'])}</span></a>
  </div>
</article>"""


def render_booking_section(product: dict, site: dict, root: str, images: list[dict[str, str]]) -> str:
    meta = availability_meta(product["availability"])
    facebook = str(site.get("facebook", "")).strip()
    phone_link = phone_href(site)
    if product["availability"] == "sold_out":
        contact_href = facebook or phone_link or f"{root}index.html#contact"
        contact_label = "استفسري عبر فيسبوك" if facebook else "اتصلي بنا"
        return f"""<section class="booking-section" id="booking" aria-labelledby="soldout-title">
  <div class="container">
    <div class="soldout-panel">
      <h2 id="soldout-title">هذه القطعة غير متوفرة حالياً</h2>
      <p>{esc(meta['note'])} يمكنك تصفح قطع أخرى من المجموعة أو التواصل معنا لمعرفة موعد توفرها.</p>
      <div class="soldout-actions">
        <a class="btn btn-primary" href="{esc(contact_href)}">{contact_label}</a>
        <a class="btn btn-outline" href="{root}index.html#products">تصفّحي قطعاً أخرى</a>
      </div>
    </div>
  </div>
</section>"""

    main_image = static_src(images[0]["src"], root)
    size_options = "\n".join(
        f'<option value="{esc(size)}">{esc(size)}</option>' for size in product["sizes"]
    )
    color_options = "\n".join(
        f'<option value="{esc(color["name"])}">{esc(color["name"])}</option>'
        for color in product.get("colors", [])
    )
    color_field = ""
    if product.get("colors"):
        color_field = f"""<div class="field">
  <label for="color">اللون <span class="req" aria-hidden="true">*</span></label>
  <select id="color" name="color" required aria-describedby="color-error">
    <option value="">اختاري اللون</option>
    {color_options}
  </select>
  <p class="field-error" id="color-error" hidden></p>
</div>"""

    city_options = "\n".join(f'<option value="{esc(city)}"></option>' for city in CITIES)
    product_url = absolute_url(str(site["baseUrl"]), f"products/{product['slug']}/")
    max_quantity = int(site.get("maxQuantity", 10))
    privacy_link = f"{root}privacy.html"


    return f"""<section class="booking-section" id="booking" aria-labelledby="booking-title">
  <div class="container">
    <div class="booking-grid">
      <div class="booking-intro">
        <p class="eyebrow">الحجز</p>
        <h2 id="booking-title">احجزي الآن</h2>
        <p class="lead">اختاري المقاس واللون وأدخلي بياناتك، ثم اضغطي «تأكيد الحجز». سنتواصل معك هاتفياً لتأكيد الطلب. لا يوجد دفع إلكتروني.</p>

        <div class="booking-product">
          <img src="{esc(main_image)}" alt="" width="80" height="100">
          <div>
            <p class="booking-product-name">{esc(product['name'])}</p>
            <p class="price">{money(int(product['price']))} <span>{esc(site['currency'])}</span></p>
            <p class="stock stock--{product['availability']}"><span class="stock-dot" aria-hidden="true"></span>{meta['label']}</p>
          </div>
        </div>

        <ul class="booking-points">
          <li>اسم المنتج يُضاف تلقائياً إلى طلب الحجز.</li>
          <li>سنتواصل معك هاتفياً لتأكيد المقاس واللون.</li>
          <li>لا يوجد دفع إلكتروني — الدفع عند التسليم.</li>
        </ul>
      </div>

      <div class="booking-card">
        <div id="form-status" class="form-alert" role="alert" hidden></div>
        <div id="error-summary" class="error-summary" role="alert" tabindex="-1" hidden>
          <h3>يرجى تصحيح الحقول التالية</h3>
          <ul id="error-list"></ul>
        </div>

        <form id="booking-form" action="#" method="post" novalidate
              data-product-name="{esc(product['name'])}"
              data-product-slug="{esc(product['slug'])}"
              data-product-url="{esc(product_url)}"
              data-price="{int(product['price'])}"
              data-currency="{esc(site['currencyCode'])}">
          <div class="form-grid">
            <div class="field">
              <label for="customer-name">الاسم الكامل <span class="req" aria-hidden="true">*</span></label>
              <input id="customer-name" name="name" type="text" autocomplete="name" maxlength="80" required
                     aria-describedby="customer-name-error">
              <p class="field-error" id="customer-name-error" hidden></p>
            </div>

            <div class="field">
              <label for="phone">رقم الهاتف <span class="req" aria-hidden="true">*</span></label>
              <input id="phone" name="phone" type="tel" inputmode="tel" autocomplete="tel" dir="ltr"
                     maxlength="20" required placeholder="01xxxxxxxxx"
                     aria-describedby="phone-hint phone-error">
              <p class="field-hint" id="phone-hint">رقم ليبي أو دولي، مثال: 0911234567</p>
              <p class="field-error" id="phone-error" hidden></p>
            </div>

            <div class="field">
              <label for="city">المدينة <span class="req" aria-hidden="true">*</span></label>
              <input id="city" name="city" type="text" autocomplete="address-level2" maxlength="80" required
                     list="city-list" aria-describedby="city-hint city-error">
              <datalist id="city-list">
                {city_options}
              </datalist>
              <p class="field-hint" id="city-hint">المدينة التي سيُرسل إليها الطلب.</p>
              <p class="field-error" id="city-error" hidden></p>
            </div>

            <div class="field">
              <label for="size">المقاس <span class="req" aria-hidden="true">*</span></label>
              <select id="size" name="size" required aria-describedby="size-error">
                <option value="">اختاري المقاس</option>
                {size_options}
              </select>
              <p class="field-error" id="size-error" hidden></p>
            </div>

            {color_field}

            <div class="field">
              <label for="quantity">الكمية <span class="req" aria-hidden="true">*</span></label>
              <input id="quantity" name="quantity" type="number" inputmode="numeric" min="1" max="{max_quantity}"
                     step="1" value="1" required aria-describedby="quantity-hint quantity-error">
              <p class="field-hint" id="quantity-hint">من 1 إلى {max_quantity} قطع.</p>
              <p class="field-error" id="quantity-error" hidden></p>
            </div>

            <div class="field field--full">
              <label for="notes">ملاحظات إضافية <span class="field-hint">(اختياري)</span></label>
              <textarea id="notes" name="notes" maxlength="300" rows="3"
                        aria-describedby="notes-hint notes-error"></textarea>
              <p class="field-hint" id="notes-hint">أي تفاصيل إضافية تساعدنا في تجهيز طلبك.</p>
              <p class="field-error" id="notes-error" hidden></p>
            </div>
          </div>

          <div class="hp-field" aria-hidden="true">
            <label for="website">الموقع الإلكتروني</label>
            <input id="website" name="website" type="text" tabindex="-1" autocomplete="off">
          </div>

          <button class="btn btn-primary form-submit" id="submit-booking" type="submit">
            <span id="submit-label">تأكيد الحجز</span>
          </button>
          <p class="form-privacy">بإرسال الطلب، توافقين على استخدام بياناتك لتأكيد الحجز فقط.
            <a href="{privacy_link}">سياسة الخصوصية</a>.</p>
        </form>

        <noscript>
          <p class="notice noscript-note">لإرسال الحجز من الموقع، يرجى تفعيل JavaScript.
            يمكنك أيضاً التواصل معنا هاتفياً على <span dir="ltr">{esc(site.get("phoneDisplay", ""))}</span>.</p>
        </noscript>

        <div class="success-panel" id="booking-success" role="status" aria-live="polite" hidden>
          <h3 id="success-title" tabindex="-1">تم استلام حجزك</h3>
          <p>شكراً لك <strong id="success-name"></strong>، سنتواصل معك على
            <span id="success-phone" dir="ltr"></span> لتأكيد <strong id="success-product"></strong>.</p>
          <p>هذا حجز مبدئي وليس دفعاً إلكترونياً. سنؤكد الطلب معك هاتفياً قبل التوصيل.</p>
          <p class="order-ref">رقم الحجز: <strong id="success-order" dir="ltr"></strong></p>
          <p class="demo-inline" id="success-demo-note" hidden>وضع تجريبي: لم يُحفظ هذا الحجز في قاعدة البيانات.</p>
          <div class="success-actions">
            <a class="btn btn-outline" id="success-facebook" href="{esc(facebook)}">تابعينا على فيسبوك</a>
            <button class="btn btn-ghost" id="reset-booking" type="button">إرسال طلب آخر</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</section>"""


def build_product_page(product: dict, site: dict) -> str:
    template = (SRC / "product.template.html").read_text(encoding="utf-8")
    root = "../../"
    images = product_images(product)
    meta = availability_meta(product["availability"])
    product_url = absolute_url(str(site["baseUrl"]), f"products/{product['slug']}/")
    og_image = product_og(product, site, images)
    image_urls = [absolute_url(str(site["baseUrl"]), image["src"]) for image in images]

    gallery_thumbs = "\n".join(
        f"""<button class="thumb" type="button" data-src="{esc(static_src(image['src'], root))}"
        data-alt="{esc(image['alt'])}" aria-pressed="{'true' if index == 0 else 'false'}"
        aria-label="عرض الصورة {index + 1} من {len(images)}">
  <img src="{esc(static_src(image['src'], root))}" alt="" width="80" height="100" loading="lazy">
</button>"""
        for index, image in enumerate(images)
    )

    if product["availability"] == "sold_out":
        facebook = str(site.get("facebook", "")).strip()
        phone_link = phone_href(site)
        contact_href = facebook or phone_link or f"{root}index.html#contact"
        contact_label = "استفسري عبر فيسبوك" if facebook else "اتصلي بنا"
        primary = f'<a class="btn btn-primary btn-lg" href="{esc(contact_href)}">{contact_label}</a>'
        mobile = f"""<div class="mobile-cta">
  <p class="mobile-cta-price">{money(int(product['price']))} {esc(site['currency'])}<span>سعر القطعة</span></p>
  <a class="btn btn-primary" href="#booking">تواصلي معنا</a>
</div>"""
    else:
        primary = '<a class="btn btn-primary btn-lg" href="#booking">احجزي الآن</a>'
        mobile = f"""<div class="mobile-cta">
  <p class="mobile-cta-price">{money(int(product['price']))} {esc(site['currency'])}<span>سعر القطعة</span></p>
  <a class="btn btn-primary" href="#booking">احجزي الآن</a>
</div>"""

    badge = f'<span class="badge">{esc(product["badge"])}</span>' if product.get("badge") else ""
    colors_html = ""
    color_names = "—"
    if product.get("colors"):
        dots = "".join(
            f'<span class="color-dot" style="background:{color["hex"]}"></span>'
            for color in product["colors"]
        )
        colors_html = f'<span class="color-dots" aria-hidden="true">{dots}</span>'
        color_names = "، ".join(color["name"] for color in product["colors"])

    details = "\n".join(f"<li>{esc(item)}</li>" for item in product.get("details", []))
    microcopy = (
        "هذه القطعة غير متوفرة حالياً — تواصلي معنا لمعرفة موعد التوفر."
        if product["availability"] == "sold_out"
        else "لا يوجد دفع إلكتروني — الحجز يُؤكد هاتفياً قبل الشحن."
    )

    values = {
        "ROOT": root,
        "HEADER": render_header(site, root),
        "FOOTER": render_footer(site, root),
        "PAGE_TITLE": f"{product['name']} — {site['storeName']}",
        "PAGE_DESCRIPTION": product["shortDescription"],
        "CANONICAL": product_url,
        "OG_IMAGE": og_image,
        "OG_IMAGE_ALT": f"{product['name']} — {site['storeName']}",
        "JSON_LD": product_json(product, site, product_url, image_urls),
        "PRODUCT_NAME": esc(product["name"]),
        "MAIN_IMAGE": esc(static_src(images[0]["src"], root)),
        "MAIN_IMAGE_ALT": esc(images[0]["alt"]),
        "BADGE_HTML": badge,
        "GALLERY_THUMBS": gallery_thumbs,
        "PRICE": money(int(product["price"])),
        "PRICE_RAW": int(product["price"]),
        "CURRENCY": esc(site["currency"]),
        "CURRENCY_CODE": esc(site["currencyCode"]),
        "SHORT_DESCRIPTION": esc(product["shortDescription"]),
        "AVAILABILITY_LABEL": meta["label"],
        "AVAILABILITY_CLASS": product["availability"],
        "AVAILABILITY_NOTE": meta["note"],
        "SIZES_TEXT": esc(" · ".join(product["sizes"])),
        "COLORS_HTML": colors_html,
        "COLOR_NAMES": esc(color_names),
        "SKU": esc(product["sku"]),
        "PRIMARY_CTA": primary,
        "MICROCOPY": microcopy,
        "DETAILS_ITEMS": details,
        "BOOKING_SECTION": render_booking_section(product, site, root, images),
        "MOBILE_CTA": mobile,
    }
    return fill(template, values)


# ---------------------------------------------------------------------------
# Home + static pages
# ---------------------------------------------------------------------------


def build_home(site: dict, products: list[dict]) -> str:
    template = (SRC / "index.template.html").read_text(encoding="utf-8")
    base = str(site["baseUrl"]).rstrip("/")
    og_candidate = "assets/img/facebook-profile.jpg"
    og_image = absolute_url(
        base,
        og_candidate if (BASE / og_candidate).exists() else "assets/img/hero.svg",
    )
    values = {
        "ROOT": "",
        "HEADER": render_header(site, "", active="home"),
        "FOOTER": render_footer(site, ""),
        "PAGE_TITLE": "بوتيك ايڤا Eva Boutique — ملابس نسائية أنيقة",
        "PAGE_DESCRIPTION": site["description"],
        "CANONICAL": base + "/",
        "OG_IMAGE": og_image,
        "OG_IMAGE_ALT": "شعار بوتيك ايڤا Eva Boutique",
        "JSON_LD": organization_json(site),
        "CONTACT_CARDS": render_contact_cards(site),
        "SITE_HOURS": esc(site.get("hours", "—")),
        "SITE_LOCATION": esc(site.get("location", "—")),
    }
    return fill(template, values)


def build_product_view(site: dict) -> str:
    template = (SRC / "product-view.template.html").read_text(encoding="utf-8")
    base = str(site["baseUrl"]).rstrip("/")
    og_candidate = "assets/img/og-product.png"
    og_image = absolute_url(
        base,
        og_candidate if (BASE / og_candidate).exists() else "assets/img/hero.svg",
    )
    values = {
        "ROOT": "",
        "HEADER": render_header(site, ""),
        "FOOTER": render_footer(site, ""),
        "PAGE_TITLE": f"المنتجات — {site['storeName']}",
        "PAGE_DESCRIPTION": site["description"],
        "CANONICAL": base + "/product.html",
        "OG_IMAGE": og_image,
        "OG_IMAGE_ALT": "بوتيك ايڤا Eva Boutique",
        "JSON_LD": organization_json(site),
        "CURRENCY": esc(site["currency"]),
        "CURRENCY_CODE": esc(site["currencyCode"]),
        "FACEBOOK": esc(site.get("facebook", "")),
        "PHONE_DISPLAY": esc(site.get("phoneDisplay", "")),
        "CITY_OPTIONS": "\n".join(
            f'<option value="{esc(city)}"></option>' for city in CITIES
        ),
    }
    return fill(template, values)


def build_static_page(
    site: dict,
    *,
    heading: str,
    description: str,
    content_path: Path,
    output_path: str,
    robots: str = "",
    updated: dt.date | None = None,
    root: str = "",
) -> None:
    template = (SRC / "page.template.html").read_text(encoding="utf-8")
    base = str(site["baseUrl"]).rstrip("/")
    og_candidate = "assets/img/facebook-profile.jpg"
    og_image = absolute_url(
        base,
        og_candidate if (BASE / og_candidate).exists() else "assets/img/hero.svg",
    )
    content = content_path.read_text(encoding="utf-8")
    content = content.replace("{{PHONE_DISPLAY}}", esc(site.get("phoneDisplay", "")))
    content = content.replace("{{PHONE_HREF}}", esc(phone_href(site)))
    content = content.replace("{{FACEBOOK_LINK}}", esc(site.get("facebook", "")))
    content = content.replace("{{ROOT}}", root)
    if re.search(r"\{\{[A-Z0-9_]+\}\}", content):
        raise BuildError(f"رموز غير معروفة داخل {content_path}")

    robots_meta = (
        '<meta name="robots" content="noindex, follow">' if robots else ""
    )
    values = {
        "ROOT": root,
        "HEADER": render_header(site, root),
        "FOOTER": render_footer(site, root),
        "PAGE_TITLE": f"{heading} — {site['storeName']}",
        "PAGE_DESCRIPTION": description,
        "CANONICAL": absolute_url(base, output_path),
        "OG_IMAGE": og_image,
        "ROBOTS_META": robots_meta,
        "PAGE_HEADING": esc(heading),
        "CONTENT": content,
        "UPDATED": arabic_date(updated or dt.date.today()),
    }
    write_text(output_path, fill(template, values))


# ---------------------------------------------------------------------------
# Config, sitemap, robots
# ---------------------------------------------------------------------------


def build_config(site: dict) -> None:
    config = {
        "storeName": site["storeName"],
        "currency": site["currency"],
        "currencyCode": site["currencyCode"],
        "locale": site["locale"],
        "demoMode": bool(site.get("demoMode")),
        "bookingEndpoint": site.get("bookingEndpoint", ""),
        "catalogEndpoint": site.get("catalogEndpoint") or site.get("bookingEndpoint", ""),
        "facebook": site.get("facebook", ""),
        "phoneDisplay": site.get("phoneDisplay", ""),
        "phoneHref": phone_href(site),
        "maxQuantity": int(site.get("maxQuantity", 10)),
    }
    content = (
        "/* Generated by tools/build.py from data/site.json. Do not edit directly. */\n"
        "window.EVA_CONFIG = "
        + json.dumps(config, ensure_ascii=False, indent=2)
        + ";\n"
    )
    write_text("assets/js/config.js", content)


def build_sitemap(site: dict, products: list[dict]) -> None:
    base = str(site["baseUrl"]).rstrip("/")
    urls = [
        (base + "/", "weekly", "1.0"),
    ]
    for product in products:
        urls.append((base + f"/products/{product['slug']}/", "weekly", "0.8"))
    urls += [
        (base + "/product.html", "weekly", "0.7"),
        (base + "/privacy.html", "yearly", "0.3"),
        (base + "/accessibility.html", "yearly", "0.3"),
    ]
    entries = "\n".join(
        f"""  <url>
    <loc>{esc(loc)}</loc>
    <changefreq>{freq}</changefreq>
    <priority>{priority}</priority>
  </url>"""
        for loc, freq, priority in urls
    )
    write_text(
        "sitemap.xml",
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + entries
        + "\n</urlset>\n",
    )
    write_text(
        "robots.txt",
        "User-agent: *\nAllow: /\n\nSitemap: " + base + "/sitemap.xml\n",
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> int:
    site = load_json(DATA / "site.json")
    products = load_json(DATA / "products.json")
    if not isinstance(site, dict) or not isinstance(products, list):
        raise BuildError("صيغة بيانات الموقع غير صحيحة.")
    resolve_booking_config(site)
    validate_site(site)
    validate_products(products, site)

    base_url = str(site["baseUrl"]).rstrip("/")

    # Assets
    write_text("assets/img/favicon.svg", favicon_svg())
    write_text("assets/img/hero.svg", hero_svg())
    for product in products:
        if not product.get("images"):
            for variant in (1, 2):
                write_text(
                    f"assets/products/{product['slug']}-{variant}.svg",
                    art_svg(product, variant),
                )

    # Remove generated pages for products that no longer exist.
    products_root = BASE / "products"
    active_slugs = {str(product["slug"]) for product in products}
    if products_root.exists():
        for child in products_root.iterdir():
            if (
                child.is_dir()
                and child.name not in active_slugs
                and (child / "index.html").exists()
            ):
                shutil.rmtree(child)

    # Pages
    write_text("index.html", build_home(site, products))
    write_text("product.html", build_product_view(site))
    for product in products:
        write_text(
            f"products/{product['slug']}/index.html",
            build_product_page(product, site),
        )

    build_static_page(
        site,
        heading="سياسة الخصوصية",
        description="كيف تجمع EVA Boutique بياناتك وتستخدمها لحماية خصوصيتك.",
        content_path=SRC / "pages" / "privacy.html",
        output_path="privacy.html",
        updated=dt.date(2026, 12, 13),
    )
    build_static_page(
        site,
        heading="إمكانية الوصول",
        description="التزام EVA Boutique بإمكانية الوصول الرقمية وتجربة استخدام متاحة للجميع.",
        content_path=SRC / "pages" / "accessibility.html",
        output_path="accessibility.html",
        updated=dt.date(2026, 12, 13),
    )
    build_static_page(
        site,
        heading="الصفحة غير موجودة",
        description="تعذّر العثور على الصفحة المطلوبة في EVA Boutique.",
        content_path=SRC / "pages" / "404.html",
        output_path="404.html",
        robots="noindex",
        root=site_root_path(site),
    )

    build_config(site)
    build_sitemap(site, products)

    # A plain .nojekyll keeps GitHub Pages from ignoring files/folders.
    write_text(".nojekyll", "")

    warnings: list[str] = []
    if site.get("demoMode"):
        warnings.append("وضع العرض التجريبي مفعّل (demoMode = true). لن تُحفظ الحجوزات في قاعدة البيانات.")
    if "example" in base_url:
        warnings.append("baseUrl ما زال نطاقاً تجريبياً. حدّثيه قبل النشر حتى تعمل روابط المشاركة وSEO بشكل صحيح.")
    if not site.get("bookingEndpoint"):
        warnings.append("bookingEndpoint فارغ: نموذج الحجز سيعرض رسالة إرشادية فقط حتى ربط قاعدة البيانات الجديدة.")

    print("تم بناء الموقع بنجاح.")
    print(f"  الصفحة الرئيسية: {(BASE / 'index.html')}")
    print(f"  عدد صفحات المنتجات: {len(products)}")
    print(f"  الخريطة: {(BASE / 'sitemap.xml')}")
    if warnings:
        print("\nتنبيهات:")
        for warning in warnings:
            print("  - " + warning)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BuildError as exc:
        print("خطأ في البناء: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
