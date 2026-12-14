#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test the deployed EVA Boutique Google Apps Script endpoint.

Usage:
    python tools/test_booking.py --health
    python tools/test_booking.py --dry-run
    python tools/test_booking.py

The booking test adds one real test row to the connected Google Sheet. Delete it
after the test (it is labelled "اختبار الربط").
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parents[1]


def request_json(url: str, payload: dict | None = None, timeout: int = 30) -> tuple[int, str]:
    headers = {"User-Agent": "EVA-Boutique-Test/1.0"}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        # text/plain avoids a CORS preflight, matching the website's request.
        headers["Content-Type"] = "text/plain;charset=utf-8"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")


def configured_endpoint() -> str:
    try:
        with (BASE / "data" / "site.json").open("r", encoding="utf-8") as data_file:
            site = json.load(data_file)
        return str(site.get("bookingEndpoint") or site.get("catalogEndpoint") or "").strip()
    except (OSError, json.JSONDecodeError):
        return ""


def first_available_variant(endpoint: str) -> tuple[dict, dict]:
    """Read the catalog and return the first active product with stock."""
    status, body = request_json(endpoint)
    if status != 200:
        raise RuntimeError(f"تعذّر تحميل المنتجات (HTTP {status}).")
    data = json.loads(body)
    if data.get("status") != "success":
        raise RuntimeError(data.get("message") or "قاعدة البيانات لم تُرجع المنتجات.")
    for product in data.get("products") or []:
        if str(product.get("status", "active")).lower() != "active":
            continue
        for variant in product.get("variants") or []:
            if int(variant.get("quantity") or 0) > 0:
                return product, variant
    raise RuntimeError("لا يوجد منتج متوفر في قاعدة البيانات لاختباره.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Test the EVA Boutique Google Sheets endpoint.")
    parser.add_argument("--endpoint", default=os.environ.get("BOOKING_ENDPOINT") or configured_endpoint())
    parser.add_argument("--url", default="https://evaboutique.example/product.html?id=1001")
    parser.add_argument("--health", action="store_true", help="Call the endpoint with GET and print the catalog status.")
    parser.add_argument("--name", default="اختبار الربط — EVA")
    parser.add_argument("--phone", default="0945147571")
    parser.add_argument("--city", default="طرابلس")
    parser.add_argument("--product-id", default="")
    parser.add_argument("--variant-id", default="")
    parser.add_argument("--quantity", type=int, default=1)
    parser.add_argument("--notes", default="صف اختبار من tools/test_booking.py — يمكن حذفه.")
    parser.add_argument("--dry-run", action="store_true", help="Print the payload without sending it.")
    args = parser.parse_args()

    endpoint = str(args.endpoint).strip()
    if not endpoint:
        print("خطأ: مرري رابط Apps Script عبر --endpoint أو ضعيه في BOOKING_ENDPOINT.", file=sys.stderr)
        return 2
    if not re.match(
        r"^https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec(?:[?#].*)?$",
        endpoint,
    ):
        print(
            "خطأ: استخدمي رابط /exec المنشور لـ Google Apps Script الذي يبدأ بـ "
            "https://script.google.com/macros/s/",
            file=sys.stderr,
        )
        return 2

    if args.health:
        status, body = request_json(endpoint)
        print(f"HTTP {status}")
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            print(body[:1000])
            print("الرد ليس JSON — تحققي من صلاحية النشر (Anyone) ومن الرابط /exec.", file=sys.stderr)
            return 1
        products = data.get("products") or []
        categories = data.get("categories") or []
        print(f"الحالة: {data.get('status', '—')}")
        print(f"الأقسام: {len(categories)} — المنتجات: {len(products)}")
        return 0 if data.get("status") == "success" else 1

    try:
        product, variant = first_available_variant(endpoint)
    except (RuntimeError, json.JSONDecodeError) as exc:
        print(f"خطأ: {exc}", file=sys.stderr)
        return 1

    product_id = args.product_id or product.get("product_id")
    variant_id = args.variant_id or variant.get("variant_id")
    price = float(product.get("price") or 0)
    product_name = str(product.get("product_name") or "قطعة")

    payload = {
        "items": [
            {
                "product_id": int(product_id) if str(product_id).isdigit() else product_id,
                "variant_id": variant_id,
                "quantity": args.quantity,
                "price": price,
                "size": variant.get("size", ""),
                "color": variant.get("color", ""),
            }
        ],
        "customer_name": args.name,
        "name": args.name,
        "customer_phone": args.phone,
        "phone": args.phone,
        "customer_city": args.city,
        "city": args.city,
        "customer_address": args.city,
        "address": args.city,
        "notes": args.notes,
        "customer": {
            "name": args.name,
            "phone": args.phone,
            "city": args.city,
            "address": args.city,
            "notes": args.notes,
        },
        "product_name": product_name,
        "total": price * args.quantity,
        "currency": "LYD",
        "language": "ar",
        "submitted_at": datetime.now(timezone.utc).isoformat(),
        "page_url": args.url,
        "source": "test-script",
        "medium": "manual",
        "campaign": "integration-test",
        "referrer": "",
        "landing_page": args.url,
        "website": "",
    }

    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"جارٍ إرسال حجز تجريبي للمنتج «{product_name}» ({variant_id})…")
    status, body = request_json(endpoint, payload)
    print(f"HTTP {status}")
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        print(body[:1000])
        print("\nالرد ليس JSON. تأكدي من:", file=sys.stderr)
        print("  - نشر Web App بصلاحية Anyone", file=sys.stderr)
        print("  - نسخ رابط /exec وليس /dev", file=sys.stderr)
        return 1
    if data.get("status") == "success":
        print(f"\n✓ تم تسجيل الحجز. رقم الطلب: {data.get('order_id', '—')}")
        print("افتحي Google Sheets للتأكد من وصول الصف وبيانات العميل. احذفي صف الاختبار بعد ذلك.")
        return 0
    print("\n✗ لم يُسجّل الحجز: " + str(data.get("message") or data.get("error") or body), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
