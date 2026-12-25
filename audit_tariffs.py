#!/usr/bin/env python3
"""
DutyMeter 2026-2027 Cross-Border Tariff & DDP Margin CI/CD Auditor.

Zero-dependency Python 3 standard-library engine auditing product catalog CSVs
and Shopify product exports against:
  - US Section 321 ($800 de minimis) repeal + FY2027 CBP MPF (91 FR 48398):
    Informal automated courier ($2.77) / postal mail fee ($7.61) <= $2,500 &
    Formal Entry Type 01 ($34.58-$670.86 at 0.3464% > $2,500)
  - EU July 1, 2026 EUR 3.00 enacted flat customs duty per 6-digit HS subheading (<= EUR 150)
    + proposed/pending EUR 2.00 Union Handling Fee (EUR 0.50 EU warehouse) + 27-state VAT
  - UK GBP 135 threshold + 20% VAT, Japan JPY 10,000 + HS 61/4202/64 exclusions + JCT,
    Canada CIRO / CUSMA thresholds + 5% GST, and Australia AUD 1,000 LVIG 10% GST.

Interactive 100% Browser-RAM Bulk CSV Simulator (zero server upload):
https://dutymeter.com/bulk-csv/
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

BULK_CSV_URL = "https://dutymeter.com/bulk-csv/?utm_source=github_action&utm_medium=step_summary"
MAIN_CALC_URL = "https://dutymeter.com/?utm_source=github_action&utm_medium=step_summary"
DISCLAIMER = (
    "Indicative 2026-2027 customs duty, MPF/UHF, and import VAT/GST/JCT estimates for "
    "commercial CI/CD margin planning. Final assessment is determined by customs at import."
)

# ECB / reference FX snapshot (units per 1 USD)
USD_TO_CURRENCY: Dict[str, float] = {
    "USD": 1.0,
    "EUR": 1.0 / 1.08,   # 1 EUR = 1.08 USD
    "GBP": 0.85 / 1.08,  # ~0.7870 GBP per USD (1 GBP = ~1.2706 USD)
    "JPY": 164.0 / 1.08, # ~151.85 JPY per USD
    "CAD": 1.50 / 1.08,  # ~1.3889 CAD per USD
    "AUD": 1.65 / 1.08,  # ~1.5278 AUD per USD
}

# 2026 EU-27 + Benchmark VAT schedules: (standard, reduced_food, reduced_book)
EU_VAT_RATES: Dict[str, Tuple[float, float, float]] = {
    "EU": (0.21, 0.09, 0.06),
    "AT": (0.20, 0.10, 0.10),
    "BE": (0.21, 0.06, 0.06),
    "BG": (0.20, 0.20, 0.09),
    "HR": (0.25, 0.13, 0.05),
    "CY": (0.19, 0.05, 0.05),
    "CZ": (0.21, 0.12, 0.00),
    "DK": (0.25, 0.25, 0.25),
    "EE": (0.24, 0.24, 0.09),
    "FI": (0.255, 0.135, 0.135),
    "FR": (0.20, 0.055, 0.055),
    "DE": (0.19, 0.07, 0.07),
    "GR": (0.24, 0.13, 0.06),
    "HU": (0.27, 0.18, 0.05),
    "IE": (0.23, 0.00, 0.00),
    "IT": (0.22, 0.10, 0.04),
    "LV": (0.21, 0.12, 0.05),
    "LT": (0.21, 0.21, 0.09),
    "LU": (0.17, 0.03, 0.03),
    "MT": (0.18, 0.00, 0.05),
    "NL": (0.21, 0.09, 0.09),
    "PL": (0.23, 0.05, 0.05),
    "PT": (0.23, 0.06, 0.06),
    "RO": (0.21, 0.11, 0.11),
    "SK": (0.23, 0.19, 0.05),
    "SI": (0.22, 0.095, 0.05),
    "ES": (0.21, 0.10, 0.04),
    "SE": (0.25, 0.12, 0.06),
}

HS_CATEGORIES: Dict[str, Dict[str, Any]] = {
    "apparel_knit": {
        "hs": "6109",
        "mfn": {"US": 0.165, "EU": 0.12, "GB": 0.12, "JP": 0.109, "CA": 0.18, "AU": 0.05},
        "jp_excluded": True,
        "tax_kind": "standard",
    },
    "apparel_woven": {
        "hs": "6205",
        "mfn": {"US": 0.165, "EU": 0.12, "GB": 0.12, "JP": 0.091, "CA": 0.17, "AU": 0.05},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
    "sneakers_textile": {
        "hs": "6404",
        "mfn": {"US": 0.20, "EU": 0.169, "GB": 0.16, "JP": 0.08, "CA": 0.18, "AU": 0.05},
        "jp_excluded": True,
        "tax_kind": "standard",
    },
    "leather_footwear": {
        "hs": "6403",
        "mfn": {"US": 0.085, "EU": 0.08, "GB": 0.08, "JP": 0.30, "CA": 0.18, "AU": 0.05},
        "jp_excluded": True,
        "tax_kind": "standard",
    },
    "leather_bags": {
        "hs": "4202",
        "mfn": {"US": 0.09, "EU": 0.03, "GB": 0.02, "JP": 0.14, "CA": 0.10, "AU": 0.05},
        "jp_excluded": True,
        "tax_kind": "standard",
    },
    "cosmetics_skincare": {
        "hs": "3304",
        "mfn": {"US": 0.00, "EU": 0.00, "GB": 0.00, "JP": 0.00, "CA": 0.065, "AU": 0.05},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
    "consumer_electronics": {
        "hs": "8517",
        "mfn": {"US": 0.00, "EU": 0.00, "GB": 0.00, "JP": 0.00, "CA": 0.00, "AU": 0.00},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
    "supplements": {
        "hs": "2106",
        "mfn": {"US": 0.064, "EU": 0.128, "GB": 0.12, "JP": 0.12, "CA": 0.095, "AU": 0.04},
        "jp_excluded": False,
        "tax_kind": "food",
    },
    "watches_jewelry": {
        "hs": "7117",
        "mfn": {"US": 0.11, "EU": 0.04, "GB": 0.04, "JP": 0.037, "CA": 0.085, "AU": 0.05},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
    "toys_games": {
        "hs": "9503",
        "mfn": {"US": 0.00, "EU": 0.047, "GB": 0.04, "JP": 0.039, "CA": 0.00, "AU": 0.05},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
    "home_kitchen": {
        "hs": "7323",
        "mfn": {"US": 0.034, "EU": 0.032, "GB": 0.02, "JP": 0.039, "CA": 0.065, "AU": 0.05},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
    "books_printed": {
        "hs": "4901",
        "mfn": {"US": 0.00, "EU": 0.00, "GB": 0.00, "JP": 0.00, "CA": 0.00, "AU": 0.00},
        "jp_excluded": False,
        "tax_kind": "book",
    },
    "auto_parts": {
        "hs": "8708",
        "mfn": {"US": 0.025, "EU": 0.045, "GB": 0.04, "JP": 0.00, "CA": 0.06, "AU": 0.05},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
    "sporting_goods": {
        "hs": "9506",
        "mfn": {"US": 0.046, "EU": 0.027, "GB": 0.02, "JP": 0.032, "CA": 0.07, "AU": 0.05},
        "jp_excluded": False,
        "tax_kind": "standard",
    },
}

CATEGORY_KEYWORDS: List[Tuple[Tuple[str, ...], str]] = [
    (("sneaker", "trainer", "athletic shoe", "running shoe", "6404"), "sneakers_textile"),
    (("boot", "loafer", "leather shoe", "footwear", "6403"), "leather_footwear"),
    (("bag", "handbag", "wallet", "backpack", "tote", "4202"), "leather_bags"),
    (("shirt", "dress", "jacket", "coat", "trouser", "denim", "jeans", "woven", "620"), "apparel_woven"),
    (("tee", "t-shirt", "hoodie", "sweater", "knit", "apparel", "clothing", "610"), "apparel_knit"),
    (("cosmetic", "skincare", "serum", "cream", "beauty", "lotion", "3304"), "cosmetics_skincare"),
    (("electronic", "phone", "charger", "headphone", "earbud", "usb", "laptop", "8517"), "consumer_electronics"),
    (("supplement", "vitamin", "protein", "tea", "food", "2106"), "supplements"),
    (("watch", "jewelry", "necklace", "ring", "bracelet", "7117"), "watches_jewelry"),
    (("toy", "game", "puzzle", "collectible", "9503"), "toys_games"),
    (("kitchen", "home", "mug", "cookware", "decor", "7323"), "home_kitchen"),
    (("book", "manual", "magazine", "4901"), "books_printed"),
    (("auto", "car part", "vehicle", "8708"), "auto_parts"),
    (("sport", "fitness", "yoga", "outdoor", "camping", "9506"), "sporting_goods"),
]


@dataclass
class SkuRecord:
    sku: str
    title: str
    origin: str
    category: str
    cogs_usd: float
    retail_price_usd: float
    shipping_usd: float
    qty: int = 1
    distinct_hs_lines: int = 1
    custom_duty_rate: Optional[float] = None
    additional_tariff_rate: Optional[float] = None


@dataclass
class RouteEvaluation:
    sku: str
    title: str
    origin: str
    destination: str
    category: str
    retail_price_usd: float
    cogs_usd: float
    shipping_usd: float
    duty_usd: float
    fee_usd: float
    import_tax_usd: float
    total_landed_cost_usd: float
    net_profit_usd: float
    net_margin_pct: float
    regime_note: str
    is_loss: bool


def _clean_float(raw: Optional[str], default: float = 0.0) -> float:
    if raw is None:
        return default
    cleaned = str(raw).strip().replace("$", "").replace("€", "").replace("£", "").replace(",", "")
    if not cleaned:
        return default
    return float(cleaned)


def _resolve_category(raw_cat: Optional[str], fallback: str) -> str:
    if not raw_cat:
        return fallback if fallback in HS_CATEGORIES else "apparel_knit"
    norm = raw_cat.strip().lower().replace("-", "_").replace(" ", "_")
    if norm in HS_CATEGORIES:
        return norm
    lower_raw = raw_cat.strip().lower()
    for keywords, target in CATEGORY_KEYWORDS:
        if any(k in lower_raw for k in keywords):
            return target
    return fallback if fallback in HS_CATEGORIES else "apparel_knit"


def _lookup_field(row: Dict[str, str], candidates: Sequence[str]) -> Optional[str]:
    lower_map = {k.strip().lower(): v for k, v in row.items() if k is not None}
    for key in candidates:
        val = lower_map.get(key.lower())
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return None


def load_catalog_csv(
    csv_path: Path,
    default_origin: str = "CN",
    default_category: str = "apparel_knit",
    default_shipping_usd: float = 6.50,
) -> List[SkuRecord]:
    if not csv_path.is_file():
        raise FileNotFoundError(f"Catalog CSV not found: {csv_path}")

    records: List[SkuRecord] = []
    last_title_by_handle: Dict[str, str] = {}

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"CSV file has no header row: {csv_path}")

        for idx, row in enumerate(reader, start=2):
            price_raw = _lookup_field(
                row,
                ("retail_price_usd", "retail_price", "price_usd", "price", "variant price"),
            )
            sku_raw = _lookup_field(
                row,
                ("sku", "variant sku", "id", "product_id"),
            )
            handle_raw = _lookup_field(row, ("handle",))
            title_raw = _lookup_field(row, ("title", "name", "product_title", "product name"))

            if handle_raw and title_raw:
                last_title_by_handle[handle_raw] = title_raw

            # Skip Shopify secondary image-only rows that have no Variant Price and no SKU
            if price_raw is None:
                continue

            retail_price_usd = _clean_float(price_raw, -1.0)
            if retail_price_usd < 0:
                continue

            sku = sku_raw or handle_raw or f"ROW-{idx}"
            title = title_raw or (last_title_by_handle.get(handle_raw or "", "")) or sku

            cogs_raw = _lookup_field(
                row,
                ("cogs_usd", "cogs", "unit_cost_usd", "unit_cost", "cost", "cost per item"),
            )
            # If Shopify export omits Cost per item, default to 35% of retail with explicit zero-fallback support
            cogs_usd = _clean_float(cogs_raw, round(retail_price_usd * 0.35, 2) if cogs_raw is None else 0.0)

            shipping_raw = _lookup_field(
                row,
                ("shipping_usd", "shipping", "freight_usd", "freight"),
            )
            shipping_usd = _clean_float(shipping_raw, default_shipping_usd)

            origin_raw = _lookup_field(
                row,
                ("origin", "origin_country", "country_of_origin", "country/region of origin"),
            )
            origin = (origin_raw or default_origin).strip().upper()[:2] or "CN"

            cat_raw = _lookup_field(
                row,
                ("category", "hs_category", "type", "product category", "hs_code", "variant hs code"),
            )
            category = _resolve_category(cat_raw, default_category)

            qty_raw = _lookup_field(row, ("qty", "quantity"))
            qty = max(1, int(float(qty_raw))) if qty_raw else 1

            hs_lines_raw = _lookup_field(row, ("distinct_hs_lines", "distinct_item_lines", "hs_lines"))
            distinct_hs_lines = max(1, int(float(hs_lines_raw))) if hs_lines_raw else 1

            custom_duty_raw = _lookup_field(row, ("custom_duty_rate", "duty_rate"))
            custom_duty_rate: Optional[float] = None
            if custom_duty_raw is not None:
                val = _clean_float(custom_duty_raw)
                custom_duty_rate = val / 100.0 if val > 1.0 else val

            add_tariff_raw = _lookup_field(row, ("additional_tariff_rate", "section_301_rate"))
            additional_tariff_rate: Optional[float] = None
            if add_tariff_raw is not None:
                val = _clean_float(add_tariff_raw)
                additional_tariff_rate = val / 100.0 if val > 1.0 else val

            records.append(
                SkuRecord(
                    sku=sku,
                    title=title,
                    origin=origin,
                    category=category,
                    cogs_usd=cogs_usd,
                    retail_price_usd=retail_price_usd,
                    shipping_usd=shipping_usd,
                    qty=qty,
                    distinct_hs_lines=distinct_hs_lines,
                    custom_duty_rate=custom_duty_rate,
                    additional_tariff_rate=additional_tariff_rate,
                )
            )

    if not records:
        raise ValueError(f"No valid product rows with retail prices found in {csv_path}")

    return records


def evaluate_route(
    item: SkuRecord,
    destination: str,
    additional_us_tariff: float = 0.20,
    min_margin_pct: float = 0.0,
    shipping_channel: str = "EXPRESS_COURIER",
    effective_date: str = "2026-11-15",
    eu_warehouse: bool = False,
) -> RouteEvaluation:
    dest = destination.strip().upper()
    if dest == "UK":
        dest = "GB"

    cat_info = HS_CATEGORIES.get(item.category, HS_CATEGORIES["apparel_knit"])
    fob_usd = item.retail_price_usd * item.qty
    shipping_usd = item.shipping_usd
    cif_usd = fob_usd + shipping_usd
    cogs_total_usd = item.cogs_usd * item.qty

    duty_usd = 0.0
    fee_usd = 0.0
    import_tax_usd = 0.0
    regime_note = ""

    if dest == "US":
        if item.origin == "US":
            regime_note = "US domestic dispatch ($0 import duty/MPF)"
        else:
            base_rate = (
                item.custom_duty_rate
                if item.custom_duty_rate is not None
                else float(cat_info["mfn"]["US"])
            )
            if item.additional_tariff_rate is not None:
                surcharge = item.additional_tariff_rate
            elif item.origin in {"CN", "HK"}:
                surcharge = additional_us_tariff
            else:
                surcharge = 0.0

            # USMCA preferential 0% check for MX/CA non-custom rates when no override
            if item.origin in {"MX", "CA"} and item.custom_duty_rate is None and surcharge == 0.0:
                effective_rate = 0.0
            else:
                effective_rate = base_rate + surcharge

            duty_usd = round(fob_usd * effective_rate, 2)

            if fob_usd > 2500.0:
                fee_usd = round(max(34.58, min(670.86, fob_usd * 0.003464)), 2)
                mpf_label = f"Formal Entry Type 01 MPF ${fee_usd:.2f}"
            elif shipping_channel.upper() == "POSTAL":
                fee_usd = 7.61
                mpf_label = "Postal CBP fee $7.61"
            else:
                fee_usd = 2.77
                mpf_label = "Informal MPF $2.77"

            regime_note = f"US Sec 321 repealed ({effective_rate * 100:.1f}% duty + FY2027 {mpf_label})"

    elif dest in EU_VAT_RATES:
        eur_per_usd = USD_TO_CURRENCY["EUR"]
        usd_per_eur = 1.0 / eur_per_usd
        fob_eur = fob_usd * eur_per_usd
        cif_eur = cif_usd * eur_per_usd

        std_vat, food_vat, book_vat = EU_VAT_RATES[dest]
        tax_kind = cat_info["tax_kind"]
        vat_rate = food_vat if tax_kind == "food" else (book_vat if tax_kind == "book" else std_vat)

        uhf_eur = 0.0
        if effective_date >= "2026-11-01":
            uhf_eur = 0.50 if eu_warehouse else 2.00

        if fob_eur <= 150.0:
            if effective_date >= "2026-07-01":
                duty_eur = 3.00 * item.distinct_hs_lines
                duty_label = f"EUR {duty_eur:.2f} enacted flat ({item.distinct_hs_lines} HS)"
            else:
                duty_eur = 0.0
                duty_label = "EUR 0 (<2026-07-01)"
            vat_eur = (cif_eur + duty_eur + uhf_eur) * vat_rate
            uhf_suffix = " (proposed)" if uhf_eur > 0 else ""
            regime_note = (
                f"EU IOSS <=150 EUR ({duty_label} + EUR {uhf_eur:.2f} UHF{uhf_suffix} + {vat_rate * 100:.1f}% VAT)"
            )
        else:
            base_rate = (
                item.custom_duty_rate
                if item.custom_duty_rate is not None
                else float(cat_info["mfn"]["EU"])
            )
            duty_eur = cif_eur * base_rate
            vat_eur = (cif_eur + duty_eur + uhf_eur) * vat_rate
            uhf_suffix = " (proposed)" if uhf_eur > 0 else ""
            regime_note = (
                f"EU Formal >150 EUR ({base_rate * 100:.1f}% CIF duty + EUR {uhf_eur:.2f} UHF{uhf_suffix} + {vat_rate * 100:.1f}% VAT)"
            )

        duty_usd = round(duty_eur * usd_per_eur, 2)
        fee_usd = round(uhf_eur * usd_per_eur, 2)
        import_tax_usd = round(vat_eur * usd_per_eur, 2)

    elif dest == "GB":
        gbp_per_usd = USD_TO_CURRENCY["GBP"]
        usd_per_gbp = 1.0 / gbp_per_usd
        fob_gbp = fob_usd * gbp_per_usd
        cif_gbp = cif_usd * gbp_per_usd
        vat_rate = 0.0 if cat_info["tax_kind"] in {"food", "book"} else 0.20

        if fob_gbp <= 135.0:
            duty_gbp = 0.0
            vat_gbp = cif_gbp * vat_rate
            regime_note = f"UK <=135 GBP (0% duty + {vat_rate * 100:.0f}% UK VAT)"
        else:
            base_rate = (
                item.custom_duty_rate
                if item.custom_duty_rate is not None
                else float(cat_info["mfn"]["GB"])
            )
            duty_gbp = cif_gbp * base_rate
            vat_gbp = (cif_gbp + duty_gbp) * vat_rate
            regime_note = f"UK >135 GBP ({base_rate * 100:.1f}% UKGT + {vat_rate * 100:.0f}% VAT)"

        duty_usd = round(duty_gbp * usd_per_gbp, 2)
        import_tax_usd = round(vat_gbp * usd_per_gbp, 2)

    elif dest == "JP":
        jpy_per_usd = USD_TO_CURRENCY["JPY"]
        usd_per_jpy = 1.0 / jpy_per_usd
        cif_jpy = cif_usd * jpy_per_usd
        jct_rate = 0.08 if cat_info["tax_kind"] == "food" else 0.10
        jp_excluded = bool(cat_info["jp_excluded"])

        if cif_jpy <= 10000.0 and not jp_excluded:
            duty_usd = 0.0
            import_tax_usd = 0.0
            regime_note = "JP <=10,000 JPY duty & JCT exempt"
        else:
            base_rate = (
                item.custom_duty_rate
                if item.custom_duty_rate is not None
                else float(cat_info["mfn"]["JP"])
            )
            duty_jpy = cif_jpy * base_rate
            jct_jpy = (cif_jpy + duty_jpy) * jct_rate
            duty_usd = round(duty_jpy * usd_per_jpy, 2)
            import_tax_usd = round(jct_jpy * usd_per_jpy, 2)
            excl_tag = " [HS excluded from 10k JPY relief]" if jp_excluded and cif_jpy <= 10000.0 else ""
            regime_note = f"JP ({base_rate * 100:.1f}% duty + {jct_rate * 100:.0f}% JCT){excl_tag}"

    elif dest == "CA":
        cad_per_usd = USD_TO_CURRENCY["CAD"]
        usd_per_cad = 1.0 / cad_per_usd
        fob_cad = fob_usd * cad_per_usd
        gst_rate = 0.0 if cat_info["tax_kind"] == "food" else 0.05
        cusma = item.origin in {"US", "MX"}

        duty_threshold = 150.0 if cusma else 20.0
        tax_threshold = 40.0 if cusma else 20.0

        base_rate = (
            item.custom_duty_rate
            if item.custom_duty_rate is not None
            else float(cat_info["mfn"]["CA"])
        )
        duty_cad = 0.0 if fob_cad <= duty_threshold else fob_cad * base_rate
        gst_cad = 0.0 if fob_cad <= tax_threshold else (fob_cad + duty_cad) * gst_rate
        duty_usd = round(duty_cad * usd_per_cad, 2)
        import_tax_usd = round(gst_cad * usd_per_cad, 2)
        regime_note = f"CA {'CUSMA' if cusma else 'CIRO'} ({base_rate * 100:.1f}% duty / 5% GST)"

    elif dest == "AU":
        aud_per_usd = USD_TO_CURRENCY["AUD"]
        usd_per_aud = 1.0 / aud_per_usd
        fob_aud = fob_usd * aud_per_usd
        cif_aud = cif_usd * aud_per_usd

        if fob_aud <= 1000.0:
            duty_aud = 0.0
            gst_aud = cif_aud * 0.10
            regime_note = "AU <=1,000 AUD LVIG (0% duty + 10% GST)"
        else:
            base_rate = (
                item.custom_duty_rate
                if item.custom_duty_rate is not None
                else float(cat_info["mfn"]["AU"])
            )
            duty_aud = fob_aud * base_rate
            gst_aud = (cif_aud + duty_aud) * 0.10
            regime_note = f"AU >1,000 AUD ({base_rate * 100:.1f}% duty + 10% GST)"

        duty_usd = round(duty_aud * usd_per_aud, 2)
        import_tax_usd = round(gst_aud * usd_per_aud, 2)

    else:
        raise ValueError(
            f"Unsupported destination '{destination}'. Supported: US, EU, all 27 EU Member States, GB/UK, JP, CA, AU."
        )

    total_landed_cost_usd = round(cogs_total_usd + shipping_usd + duty_usd + fee_usd + import_tax_usd, 2)
    net_profit_usd = round(fob_usd - total_landed_cost_usd, 2)
    net_margin_pct = round((net_profit_usd / fob_usd) * 100.0, 2) if fob_usd > 0 else -100.0
    is_loss = net_margin_pct < min_margin_pct

    return RouteEvaluation(
        sku=item.sku,
        title=item.title,
        origin=item.origin,
        destination=dest,
        category=item.category,
        retail_price_usd=round(fob_usd, 2),
        cogs_usd=round(cogs_total_usd, 2),
        shipping_usd=round(shipping_usd, 2),
        duty_usd=duty_usd,
        fee_usd=fee_usd,
        import_tax_usd=import_tax_usd,
        total_landed_cost_usd=total_landed_cost_usd,
        net_profit_usd=net_profit_usd,
        net_margin_pct=net_margin_pct,
        regime_note=regime_note,
        is_loss=is_loss,
    )


def render_markdown_summary(
    evaluations: Sequence[RouteEvaluation],
    total_skus: int,
    loss_skus: int,
    max_loss_skus: int,
    min_margin_pct: float,
    effective_date: str,
) -> str:
    passed = loss_skus <= max_loss_skus
    status_badge = "PASS" if passed else "FAIL"
    loss_routes = sum(1 for e in evaluations if e.is_loss)
    lowest_margin = min((e.net_margin_pct for e in evaluations), default=0.0)
    total_tax_duty = sum(e.duty_usd + e.fee_usd + e.import_tax_usd for e in evaluations)

    lines: List[str] = [
        f"## DutyMeter 2026 Cross-Border Tariff & DDP Margin Audit — `{status_badge}`",
        "",
        (
            f"- **SKUs Audited:** `{total_skus}` · **Corridor Routes:** `{len(evaluations)}` · "
            f"**Effective Date:** `{effective_date}`"
        ),
        (
            f"- **At-Risk / Loss SKUs (`< {min_margin_pct:.1f}%` DDP Margin):** `{loss_skus}` "
            f"(Threshold: `<= {max_loss_skus}`, Failing Routes: `{loss_routes}`)"
        ),
        (
            f"- **Lowest Observed DDP Margin:** `{lowest_margin:.2f}%` · "
            f"**Aggregate Duty + MPF/UHF + Import Tax (1x catalog):** `${total_tax_duty:.2f}`"
        ),
        "",
        "| Status | SKU | Route | Retail | COGS+Ship | Duty | MPF/UHF | VAT/GST | DDP Profit | DDP Margin | 2026 Regime |",
        "| :--- | :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    # Sort worst margin first so margin killers are immediately visible in PR checks
    sorted_evals = sorted(evaluations, key=lambda r: (not r.is_loss, r.net_margin_pct))
    for ev in sorted_evals[:50]:
        icon = "LOSS" if ev.is_loss else "OK"
        cogs_ship = ev.cogs_usd + ev.shipping_usd
        lines.append(
            f"| **{icon}** | `{ev.sku}` | `{ev.origin}->{ev.destination}` | "
            f"${ev.retail_price_usd:.2f} | ${cogs_ship:.2f} | ${ev.duty_usd:.2f} | "
            f"${ev.fee_usd:.2f} | ${ev.import_tax_usd:.2f} | "
            f"${ev.net_profit_usd:.2f} | **{ev.net_margin_pct:.1f}%** | {ev.regime_note} |"
        )

    if len(sorted_evals) > 50:
        lines.append(
            f"| ... | *+{len(sorted_evals) - 50} more routes* | — | — | — | — | — | — | — | — | Run full export at dutymeter.com/bulk-csv/ |"
        )

    lines.extend(
        [
            "",
            (
                f"> **Reprice & Export DDP Catalog (100% Browser RAM, Zero Server Upload):** "
                f"Drop your full Shopify / ERP CSV into **[https://dutymeter.com/bulk-csv/]({BULK_CSV_URL})** "
                f"to simulate multi-origin shifts (`CN` vs `VN`/`MX`) and export breakeven DDP retail prices "
                f"(or inspect single-shipment breakdowns at **[dutymeter.com]({MAIN_CALC_URL})**)."
            ),
            f"> *{DISCLAIMER}*",
            "",
        ]
    )
    return "\n".join(lines)


def run_audit(
    csv_path: Path,
    destinations: Sequence[str],
    default_origin: str = "CN",
    default_category: str = "apparel_knit",
    default_shipping_usd: float = 6.50,
    additional_us_tariff: float = 0.20,
    min_margin_pct: float = 0.0,
    max_loss_skus: int = 0,
    shipping_channel: str = "EXPRESS_COURIER",
    effective_date: str = "2026-11-15",
    eu_warehouse: bool = False,
    json_output: Optional[Path] = None,
) -> Tuple[int, Dict[str, Any], str]:
    items = load_catalog_csv(
        csv_path=csv_path,
        default_origin=default_origin,
        default_category=default_category,
        default_shipping_usd=default_shipping_usd,
    )

    clean_dests = [d.strip().upper() for d in destinations if d.strip()]
    if not clean_dests:
        clean_dests = ["US", "DE"]

    evaluations: List[RouteEvaluation] = []
    loss_sku_set = set()

    for item in items:
        for dest in clean_dests:
            ev = evaluate_route(
                item=item,
                destination=dest,
                additional_us_tariff=additional_us_tariff,
                min_margin_pct=min_margin_pct,
                shipping_channel=shipping_channel,
                effective_date=effective_date,
                eu_warehouse=eu_warehouse,
            )
            evaluations.append(ev)
            if ev.is_loss:
                loss_sku_set.add(item.sku)

    loss_skus = len(loss_sku_set)
    loss_routes = sum(1 for e in evaluations if e.is_loss)
    lowest_margin_pct = round(min((e.net_margin_pct for e in evaluations), default=0.0), 2)
    total_duty_tax_usd = round(
        sum(e.duty_usd + e.fee_usd + e.import_tax_usd for e in evaluations), 2
    )

    markdown = render_markdown_summary(
        evaluations=evaluations,
        total_skus=len(items),
        loss_skus=loss_skus,
        max_loss_skus=max_loss_skus,
        min_margin_pct=min_margin_pct,
        effective_date=effective_date,
    )

    report: Dict[str, Any] = {
        "passed": loss_skus <= max_loss_skus,
        "total_skus": len(items),
        "audited_routes": len(evaluations),
        "loss_skus": loss_skus,
        "loss_routes": loss_routes,
        "max_loss_skus": max_loss_skus,
        "min_margin_pct": min_margin_pct,
        "lowest_margin_pct": lowest_margin_pct,
        "total_duty_tax_usd": total_duty_tax_usd,
        "effective_date": effective_date,
        "bulk_simulator_url": "https://dutymeter.com/bulk-csv/",
        "disclaimer": DISCLAIMER,
        "evaluations": [asdict(e) for e in evaluations],
    }

    if json_output:
        json_output.parent.mkdir(parents=True, exist_ok=True)
        json_output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    exit_code = 0 if loss_skus <= max_loss_skus else 1
    return exit_code, report, markdown


def _write_github_outputs(report: Dict[str, Any], markdown: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write(markdown + "\n")

    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as handle:
            handle.write(f"total-skus={report['total_skus']}\n")
            handle.write(f"audited-routes={report['audited_routes']}\n")
            handle.write(f"loss-skus={report['loss_skus']}\n")
            handle.write(f"loss-routes={report['loss_routes']}\n")
            handle.write(f"lowest-margin-pct={report['lowest_margin_pct']}\n")
            handle.write(f"total-duty-tax-usd={report['total_duty_tax_usd']}\n")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit Shopify / e-commerce CSV catalogs for 2026-2027 DDP tariff margin losses."
    )
    parser.add_argument(
        "--csv-path",
        default=os.environ.get("INPUT_CSV_PATH", "products.csv"),
        help="Path to products.csv or Shopify export CSV.",
    )
    parser.add_argument(
        "--destinations",
        default=os.environ.get("INPUT_DESTINATIONS", "US,DE"),
        help="Comma-separated destination ISO-2 codes (e.g. US,DE,FR,GB,JP).",
    )
    parser.add_argument(
        "--default-origin",
        default=os.environ.get("INPUT_DEFAULT_ORIGIN", "CN"),
        help="Fallback origin ISO-2 code (default: CN).",
    )
    parser.add_argument(
        "--default-category",
        default=os.environ.get("INPUT_DEFAULT_CATEGORY", "apparel_knit"),
        help="Fallback HS product category (default: apparel_knit).",
    )
    parser.add_argument(
        "--default-shipping-usd",
        type=float,
        default=float(os.environ.get("INPUT_DEFAULT_SHIPPING_USD", "6.50")),
        help="Fallback parcel shipping in USD (default: 6.50).",
    )
    parser.add_argument(
        "--additional-us-tariff",
        type=float,
        default=float(os.environ.get("INPUT_ADDITIONAL_US_TARIFF", "0.20")),
        help="Additional US Section 301 / reciprocal surcharge for CN/HK origins (default: 0.20).",
    )
    parser.add_argument(
        "--min-margin-pct",
        type=float,
        default=float(os.environ.get("INPUT_MIN_MARGIN_PCT", "0.0")),
        help="Minimum acceptable DDP net margin percentage (default: 0.0).",
    )
    parser.add_argument(
        "--max-loss-skus",
        type=int,
        default=int(os.environ.get("INPUT_MAX_LOSS_SKUS", "0")),
        help="Maximum allowed loss SKUs before exiting 1 (default: 0).",
    )
    parser.add_argument(
        "--shipping-channel",
        default=os.environ.get("INPUT_SHIPPING_CHANNEL", "EXPRESS_COURIER"),
        choices=["EXPRESS_COURIER", "POSTAL"],
        help="US shipping channel: EXPRESS_COURIER ($2.77 FY2027 informal MPF) or POSTAL ($7.61 FY2027 CBP mail fee).",
    )
    parser.add_argument(
        "--effective-date",
        default=os.environ.get("INPUT_EFFECTIVE_DATE", "2026-11-15"),
        help="Customs clearance date YYYY-MM-DD (default: 2026-11-15).",
    )
    parser.add_argument(
        "--eu-warehouse",
        action="store_true",
        default=os.environ.get("INPUT_EU_WAREHOUSE", "false").strip().lower() == "true",
        help="Use EU warehouse proposed UHF (EUR 0.50 instead of proposed EUR 2.00; pending final adoption).",
    )
    parser.add_argument(
        "--json-output",
        default=os.environ.get("INPUT_JSON_OUTPUT", ""),
        help="Optional path to write JSON report.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    json_out = Path(args.json_output) if args.json_output else None
    exit_code, report, markdown = run_audit(
        csv_path=Path(args.csv_path),
        destinations=args.destinations.split(","),
        default_origin=args.default_origin,
        default_category=args.default_category,
        default_shipping_usd=args.default_shipping_usd,
        additional_us_tariff=args.additional_us_tariff,
        min_margin_pct=args.min_margin_pct,
        max_loss_skus=args.max_loss_skus,
        shipping_channel=args.shipping_channel,
        effective_date=args.effective_date,
        eu_warehouse=args.eu_warehouse,
        json_output=json_out,
    )
    print(markdown)
    _write_github_outputs(report, markdown)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
