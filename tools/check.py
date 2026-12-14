#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Static QA checks for the EVA Boutique site.

Run after `python tools/build.py`:
    python tools/check.py

Checks links, images, labels, duplicate IDs, headings, booking form wiring,
JSON-LD, sitemap and the Google Sheets config placeholder.
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

errors: list[str] = []
warnings: list[str] = []
SITE_BASE_PATH = ""


def error(message: str) -> None:
    errors.append(message)


def warning(message: str) -> None:
    warnings.append(message)


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict[str, str]]] = []
        self.ids: list[str] = []
        self.title = ""
        self._in_title = False
        self._title_parts: list[str] = []
        self.anchors: list[dict] = []
        self._current_anchor: dict | None = None
        self.buttons: list[dict] = []
        self._current_button: dict | None = None
        self.headings: list[dict] = []
        self._current_heading: dict | None = None
        self.images: list[dict[str, str]] = []
        self.labels: list[dict[str, str]] = []
        self.fields: list[dict[str, str]] = []
        self.forms: list[dict[str, str]] = []
        self.links: list[dict[str, str]] = []
        self.metas: list[dict[str, str]] = []
        self.scripts: list[dict[str, str]] = []
        self.json_ld: list[str] = []
        self._current_json: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: (value if value is not None else "") for key, value in attrs}
        self.tags.append((tag, values))
        if "id" in values:
            self.ids.append(values["id"])
        if tag == "html":
            self.html_attrs = values
        elif tag == "title":
            self._in_title = True
        elif tag == "a":
            anchor = {"attrs": values, "text": ""}
            self.anchors.append(anchor)
            self._current_anchor = anchor
        elif tag == "button":
            button = {"attrs": values, "text": ""}
            self.buttons.append(button)
            self._current_button = button
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            heading = {"tag": tag, "text": ""}
            self.headings.append(heading)
            self._current_heading = heading
        elif tag == "img":
            self.images.append(values)
        elif tag == "label":
            self.labels.append(values)
        elif tag in ("input", "select", "textarea"):
            self.fields.append(values)
        elif tag == "form":
            self.forms.append(values)
        elif tag == "link":
            self.links.append(values)
        elif tag == "meta":
            self.metas.append(values)
        elif tag == "script":
            self.scripts.append(values)
            if "ld+json" in values.get("type", ""):
                self._current_json = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        if self._current_anchor is not None:
            self._current_anchor["text"] += data
        if self._current_button is not None:
            self._current_button["text"] += data
        if self._current_heading is not None:
            self._current_heading["text"] += data
        if self._current_json is not None:
            self._current_json.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "a":
            self._current_anchor = None
        elif tag == "button":
            self._current_button = None
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._current_heading = None
        elif tag == "script" and self._current_json is not None:
            self.json_ld.append("".join(self._current_json))
            self._current_json = None

    @property
    def title_text(self) -> str:
        return "".join(self._title_parts).strip()

    def meta(self, key: str, prop: bool = False) -> str:
        attr = "property" if prop else "name"
        for meta in self.metas:
            if meta.get(attr) == key:
                return meta.get("content", "")
        return ""

    def canonical(self) -> str:
        for link in self.links:
            if "canonical" in link.get("rel", "").split():
                return link.get("href", "")
        return ""


_info_cache: dict[Path, PageParser] = {}


def get_info(path: Path) -> PageParser:
    path = path.resolve()
    if path not in _info_cache:
        parser = PageParser()
        parser.feed(path.read_text(encoding="utf-8"))
        _info_cache[path] = parser
    return _info_cache[path]


def resolve_link(page: Path, href: str) -> tuple[Path | None, str]:
    parsed = urlsplit(href)
    if parsed.scheme or parsed.netloc:
        return None, ""
    path = unquote(parsed.path)
    if not path:
        return page.resolve(), parsed.fragment
    if path.startswith("/"):
        if SITE_BASE_PATH and (
            path == SITE_BASE_PATH or path.startswith(SITE_BASE_PATH + "/")
        ):
            path = path[len(SITE_BASE_PATH) :] or "/"
        target = BASE / path.lstrip("/")
    else:
        target = page.parent / path
    if path.endswith("/"):
        target = target / "index.html"
    elif target.is_dir():
        target = target / "index.html"
    return target.resolve(), parsed.fragment


def resolve_asset(page: Path, ref: str) -> Path:
    """Resolve an asset reference, including root-relative paths used by 404.html."""
    path = unquote(ref)
    if path.startswith("/"):
        if SITE_BASE_PATH and (
            path == SITE_BASE_PATH or path.startswith(SITE_BASE_PATH + "/")
        ):
            path = path[len(SITE_BASE_PATH) :] or "/"
        return (BASE / path.lstrip("/")).resolve()
    return (page.parent / path).resolve()


def check_base_path_refs(page: Path) -> None:
    if not SITE_BASE_PATH:
        return
    expected_root = SITE_BASE_PATH + "/"
    parser = get_info(page)
    for tag, attrs in parser.tags:
        attr = (
            "src"
            if tag in ("img", "script")
            else "href"
            if tag in ("a", "link")
            else ""
        )
        ref = attrs.get(attr, "").strip() if attr else ""
        parsed = urlsplit(ref)
        if parsed.scheme or parsed.netloc:
            continue
        path = parsed.path
        if (
            path.startswith("/")
            and not path.startswith("//")
            and not path.startswith(expected_root)
        ):
            error(f"{page.relative_to(BASE)}: المسار لا يحترم بادئة الموقع {expected_root} → {ref}")


def check_internal_links(page: Path, parser: PageParser) -> None:
    for anchor in parser.anchors:
        href = anchor["attrs"].get("href", "").strip()
        if not href:
            error(f"{page.relative_to(BASE)}: رابط بدون href.")
            continue
        if href == "#":
            warning(f"{page.relative_to(BASE)}: يوجد رابط href=\"#\".")
            continue
        if href.startswith(("mailto:", "tel:", "https://", "http://", "data:", "javascript:")):
            if href.startswith("http://"):
                warning(f"{page.relative_to(BASE)}: رابط غير آمن http:// — {href}")
            continue
        target, fragment = resolve_link(page, href)
        if target is None:
            continue
        if not target.exists():
            error(f"{page.relative_to(BASE)}: رابط داخلي مكسور → {href}")
            continue
        if fragment and target.suffix.lower() == ".html":
            target_info = get_info(target)
            if fragment not in target_info.ids:
                error(f"{page.relative_to(BASE)}: المرساة #{fragment} غير موجودة في {target.relative_to(BASE)}")


def check_page(page: Path, *, product: dict | None = None) -> None:
    rel = page.relative_to(BASE)
    if not page.exists():
        error(f"{rel}: الصفحة غير موجودة.")
        return
    parser = get_info(page)
    html_attrs = getattr(parser, "html_attrs", {})
    if html_attrs.get("lang") != "ar":
        error(f"{rel}: يجب أن يكون lang=\"ar\".")
    if html_attrs.get("dir") != "rtl":
        error(f"{rel}: يجب أن يكون dir=\"rtl\".")

    if not parser.title_text:
        error(f"{rel}: عنوان الصفحة <title> فارغ.")
    elif len(parser.title_text) > 95:
        warning(f"{rel}: عنوان الصفحة طويل ({len(parser.title_text)} حرفاً).")

    if not parser.meta("description"):
        error(f"{rel}: وصف meta description مفقود.")
    if not parser.meta("viewport"):
        error(f"{rel}: meta viewport مفقود.")

    h1s = [h for h in parser.headings if h["tag"] == "h1"]
    if len(h1s) != 1:
        error(f"{rel}: يجب وجود عنوان H1 واحد، وُجد {len(h1s)}.")
    previous_level = 0
    for heading in parser.headings:
        level = int(heading["tag"][1])
        if previous_level and level > previous_level + 1:
            error(f"{rel}: قفزة في ترتيب العناوين من h{previous_level} إلى h{level}.")
        previous_level = level
        if not heading["text"].strip():
            warning(f"{rel}: عنوان {heading['tag']} فارغ.")

    if len(parser.ids) != len(set(parser.ids)):
        duplicates = sorted({item for item in parser.ids if parser.ids.count(item) > 1})
        error(f"{rel}: معرّفات id مكررة: {', '.join(duplicates)}")

    if parser.ids and "main" not in parser.ids:
        error(f"{rel}: عنصر <main id=\"main\"> مفقود.")

    skip = [a for a in parser.anchors if "skip-link" in a["attrs"].get("class", "")]
    if not skip:
        error(f"{rel}: رابط تجاوز المحتوى (skip link) مفقود.")

    for image in parser.images:
        if "alt" not in image:
            error(f"{rel}: صورة بدون نص بديل alt → {image.get('src', '?')}")

    for label in parser.labels:
        target = label.get("for", "")
        if target and target not in parser.ids:
            error(f"{rel}: label for=\"{target}\" لا يشير إلى حقل موجود.")

    for tag, attrs in parser.tags:
        for attr in ("aria-describedby", "aria-labelledby"):
            if attr in attrs:
                for ref in attrs[attr].split():
                    if ref not in parser.ids:
                        error(f"{rel}: {attr} يشير إلى معرّف غير موجود: {ref}")

    for anchor in parser.anchors:
        text = anchor["text"].strip()
        label = anchor["attrs"].get("aria-label", "").strip()
        if not text and not label:
            error(f"{rel}: رابط بدون اسم مفهوم → {anchor['attrs'].get('href', '?')}")

    for button in parser.buttons:
        text = button["text"].strip()
        label = button["attrs"].get("aria-label", "").strip()
        if not text and not label:
            error(f"{rel}: زر بدون اسم مفهوم.")

    for image in parser.images:
        src = image.get("src", "")
        if not src or src.startswith(("http://", "https://", "data:")):
            continue
        target = resolve_asset(page, src)
        if not target.exists():
            error(f"{rel}: صورة مفقودة → {src}")

    for tag in ("link", "script"):
        for item in parser.links if tag == "link" else parser.scripts:
            href = item.get("href") if tag == "link" else item.get("src")
            if not href or href.startswith(("http://", "https://", "data:")):
                continue
            target = resolve_asset(page, href)
            if not target.exists():
                error(f"{rel}: ملف {tag} مفقود → {href}")

    if "{{" in page.read_text(encoding="utf-8"):
        error(f"{rel}: رموز قالب غير مستبدلة ({{{{...}}}}).")

    canonical = parser.canonical()
    if not canonical:
        error(f"{rel}: canonical مفقود.")
    elif not re.match(r"^https://", canonical):
        error(f"{rel}: canonical يجب أن يكون رابطاً مطلقاً بـ https.")

    check_internal_links(page, parser)

    if product:
        check_product_page(page, parser, product)


def check_product_page(page: Path, parser: PageParser, product: dict) -> None:
    rel = page.relative_to(BASE)
    if not any(product["name"] in h["text"] for h in parser.headings if h["tag"] == "h1"):
        error(f"{rel}: عنوان H1 لا يحتوي اسم المنتج.")
    if product["shortDescription"] not in parser.meta("description"):
        warning(f"{rel}: meta description لا يطابق وصف المنتج.")

    forms = [f for f in parser.forms if f.get("id") == "booking-form"]
    sold_out = product["availability"] == "sold_out"
    if sold_out:
        if forms:
            error(f"{rel}: منتج غير متوفر يجب ألا يعرض نموذج حجز.")
        if not any("soldout-title" == h_id for h_id in parser.ids):
            error(f"{rel}: لوحة \"غير متوفر\" مفقودة.")
        return

    if len(forms) != 1:
        error(f"{rel}: نموذج الحجز مفقود أو مكرر.")
        return
    form = forms[0]
    if form.get("data-product-name") != product["name"]:
        error(f"{rel}: data-product-name لا يطابق اسم المنتج.")
    if form.get("data-product-slug") != product["slug"]:
        error(f"{rel}: data-product-slug لا يطابق slug المنتج.")
    if form.get("novalidate") is None:
        error(f"{rel}: النموذج يحتاج novalidate للتحقق المخصص.")

    field_names = {field.get("name", "") for field in parser.fields}
    for required in ("name", "phone", "city", "size", "quantity", "notes"):
        if required not in field_names:
            error(f"{rel}: حقل الحجز «{required}» مفقود.")
    if product.get("colors") and "color" not in field_names:
        error(f"{rel}: حقل اللون مفقود.")

    field_ids = {field.get("id", "") for field in parser.fields}
    for required_id in ("customer-name", "phone", "city", "size", "quantity", "notes"):
        if required_id not in field_ids:
            error(f"{rel}: معرّف الحقل {required_id} مفقود.")
        label = next((l for l in parser.labels if l.get("for") == required_id), None)
        if not label:
            error(f"{rel}: الحقل {required_id} بلا label مرتبط.")

    for element_id in ("error-summary", "error-list", "form-status", "booking-success", "success-order"):
        if element_id not in parser.ids:
            error(f"{rel}: عنصر {element_id} مفقود.")
    if "error-summary" in parser.ids:
        summary = next(t for t in parser.tags if t[0] == "div" and t[1].get("id") == "error-summary")
        if summary[1].get("role") != "alert":
            error(f"{rel}: ملخص الأخطاء يحتاج role=\"alert\".")

    for field in parser.fields:
        if field.get("name") in ("name", "phone", "city", "size", "quantity") and "required" not in field:
            error(f"{rel}: الحقل {field.get('name')} يجب أن يكون required.")

    if "copy-feedback" not in parser.ids:
        error(f"{rel}: عنصر نسخ رابط المنتج مفقود.")
    if not any("data-copy-link" in a["attrs"] for a in parser.buttons):
        error(f"{rel}: زر نسخ رابط المنتج مفقود.")

    if product["price"] and str(product["price"]) not in page.read_text(encoding="utf-8"):
        error(f"{rel}: السعر غير ظاهر في الصفحة.")


def check_json_ld(page: Path, parser: PageParser, product: dict | None = None) -> None:
    if not parser.json_ld:
        error(f"{page.relative_to(BASE)}: JSON-LD مفقود.")
        return
    for raw in parser.json_ld:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            error(f"{page.relative_to(BASE)}: JSON-LD غير صالح ({exc}).")
            continue
        if not product:
            continue
        graph = data.get("@graph", [])
        product_node = next((node for node in graph if node.get("@type") == "Product"), None)
        if not product_node:
            error(f"{page.relative_to(BASE)}: Product JSON-LD مفقود.")
            continue
        if product_node.get("name") != product["name"]:
            error(f"{page.relative_to(BASE)}: اسم المنتج في JSON-LD غير مطابق.")
        offer = product_node.get("offers", {})
        if str(offer.get("price")) != str(product["price"]):
            error(f"{page.relative_to(BASE)}: السعر في JSON-LD غير مطابق.")
        if not offer.get("availability", "").startswith("https://schema.org/"):
            error(f"{page.relative_to(BASE)}: availability في JSON-LD غير صالح.")


def check_sitemap(base_url: str, products: list[dict]) -> None:
    path = BASE / "sitemap.xml"
    if not path.exists():
        error("sitemap.xml مفقود.")
        return
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        error(f"sitemap.xml غير صالح: {exc}")
        return
    namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [node.text or "" for node in tree.getroot().findall(".//sm:loc", namespace)]
    if not locs:
        error("sitemap.xml لا يحتوي روابط.")
    if any("#" in loc for loc in locs):
        error("sitemap.xml يحتوي روابط بمرساة (#) — يجب أن تحتوي صفحات فقط.")
    expected_home = base_url.rstrip("/") + "/"
    if expected_home not in locs:
        error("sitemap.xml لا يحتوي الصفحة الرئيسية.")
    for product in products:
        expected = base_url.rstrip("/") + f"/products/{product['slug']}/"
        if expected not in locs:
            error(f"sitemap.xml لا يحتوي المنتج {product['slug']}.")
    if len(locs) != len(set(locs)):
        error("sitemap.xml يحتوي روابط مكررة.")
    robots = (BASE / "robots.txt").read_text(encoding="utf-8") if (BASE / "robots.txt").exists() else ""
    if "Sitemap:" not in robots:
        error("robots.txt لا يشير إلى sitemap.xml.")


def main() -> int:
    global SITE_BASE_PATH
    site = json.loads((DATA / "site.json").read_text(encoding="utf-8"))
    products = json.loads((DATA / "products.json").read_text(encoding="utf-8"))
    base_url = site["baseUrl"].rstrip("/")
    SITE_BASE_PATH = urlsplit(base_url).path.rstrip("/")

    home = BASE / "index.html"
    check_page(home)
    home_parser = get_info(home)
    check_json_ld(home, home_parser)
    for product in products:
        page = BASE / "products" / product["slug"] / "index.html"
        check_page(page, product=product)
        if page.exists():
            check_json_ld(page, get_info(page), product=product)
        if f"products/{product['slug']}/" not in home.read_text(encoding="utf-8"):
            error(f"الصفحة الرئيسية لا تحتوي رابط المنتج {product['slug']}.")

    check_page(BASE / "privacy.html")
    check_page(BASE / "accessibility.html")
    check_page(BASE / "404.html")
    check_base_path_refs(BASE / "404.html")
    check_page(BASE / "product.html")
    if "noindex" not in (BASE / "404.html").read_text(encoding="utf-8"):
        error("صفحة 404 يجب أن تحتوي noindex.")

    # Titles must be unique.
    titles: dict[str, str] = {}
    for page in [home, BASE / "product.html", BASE / "privacy.html", BASE / "accessibility.html", BASE / "404.html"] + [
        BASE / "products" / product["slug"] / "index.html" for product in products
    ]:
        if not page.exists():
            continue
        title = get_info(page).title_text
        if title in titles:
            error(f"عنوان صفحة مكرر: «{title}» في {page.relative_to(BASE)} و{titles[title]}")
        titles[title] = str(page.relative_to(BASE))

    check_sitemap(base_url, products)

    config_path = BASE / "assets" / "js" / "config.js"
    if not config_path.exists():
        error("assets/js/config.js مفقود.")
        config = {}
    else:
        config_text = config_path.read_text(encoding="utf-8")
        match = re.search(r"window\.EVA_CONFIG\s*=\s*(\{.*\});", config_text, re.S)
        if not match:
            error("assets/js/config.js لا يحتوي إعداداً صالحاً.")
            config = {}
        else:
            try:
                config = json.loads(match.group(1))
            except json.JSONDecodeError:
                error("assets/js/config.js يحتوي JSON غير صالح.")
                config = {}

    if config.get("demoMode"):
        warning("وضع العرض التجريبي مفعّل: الحجوزات لن تُحفظ في قاعدة البيانات.")
    if not config.get("bookingEndpoint"):
        warning("bookingEndpoint فارغ: نموذج الحجز سيعرض رسالة إرشادية حتى ربط قاعدة البيانات.")
    if not config.get("catalogEndpoint"):
        warning("catalogEndpoint فارغ: لن تُعرض المنتجات من قاعدة البيانات.")
    if "example" in base_url:
        warning("baseUrl تجريبي: روابط المشاركة وSEO لن تعمل قبل تحديثه.")
    if not str(site.get("phoneDisplay", "")).strip():
        warning("رقم الهاتف غير مضبوط في data/site.json.")

    for product in products:
        og = BASE / "assets" / "og" / f"{product['slug']}.png"
        if not og.exists():
            warning(f"صورة OG للمنتج {product['slug']} غير موجودة (سيُستخدم SVG، وقد لا تعرضه فيسبوك).")
    if not (BASE / "assets" / "og" / "og-home.png").exists():
        warning("صورة OG للصفحة الرئيسية غير موجودة (سيُستخدم SVG).")

    print("نتيجة الفحص")
    print(f"  الصفحات: {2 + len(products) + 3}")
    print(f"  المنتجات: {len(products)}")
    print(f"  الأخطاء: {len(errors)}")
    print(f"  التنبيهات: {len(warnings)}")
    if errors:
        print("\nأخطاء:")
        for item in errors:
            print("  ✗ " + item)
    if warnings:
        print("\nتنبيهات:")
        for item in warnings:
            print("  ! " + item)
    if not errors:
        print("\n✓ جميع الفحوصات الأساسية ناجحة.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
