# DutyMeter 2026 Tariff & DDP Margin Audit — GitHub Action

[![CI](https://github.com/folkkey/dutymeter-tariff-audit-action/actions/workflows/ci.yml/badge.svg)](https://github.com/folkkey/dutymeter-tariff-audit-action/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/folkkey/dutymeter-tariff-audit-action?color=2563eb&label=release)](https://github.com/folkkey/dutymeter-tariff-audit-action/releases)
[![Zero Dependencies](https://img.shields.io/badge/python-3.9%2B%20stdlib%20(0%20deps)-16a34a)](./audit_tariffs.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b.svg)](./LICENSE)
[![Browser Bulk CSV Simulator](https://img.shields.io/badge/Browser--RAM%20Bulk%20CSV-dutymeter.com%2Fbulk--csv-0f172a)](https://dutymeter.com/bulk-csv/)

Prevent silent cross-border gross-margin wipeouts in CI/CD before product price updates merge.

**`folkkey/dutymeter-tariff-audit-action@v1`** is a zero-dependency composite GitHub Action (pure Python 3 stdlib, sub-second runtime, zero external network calls or COGS uploads) that audits a repository's `products.csv` or native **Shopify Product CSV export** against **2026–2027 cross-border customs & de minimis reforms**:

- **United States — Section 321 (`$800` De Minimis) Repeal & FY2027 CBP MPF (`91 FR 48398`):** Models MFN duty + Section 301 / reciprocal surcharges from `$0.01` FOB value alongside **FY2027 CBP Informal Entry MPF** (`$2.77` automated informal courier / `$7.61` postal mail fee `<= $2,500`) and **Formal Entry Type 01 MPF** (`0.3464%`, clamped `$34.58–$670.86` above `$2,500`).
- **European Union (All 27 Member States) — July 2026 `€3.00/HS` Enacted Flat Duty + Proposed `€2.00` UHF:** Replaces legacy sub-`€150` duty-free treatment with the **enacted `€3.00` flat customs duty per distinct 6-digit HS subheading** (`2026-07-01`), the **proposed / pending-adoption `€2.00` direct-parcel Union Handling Fee** (`€0.50` EU bonded/3PL warehouse, target `2026-11-01`), and exact destination Member State Import VAT (`17%–27%`) on `(CIF + duty + UHF)`.
- **UK (`£135` + 20% VAT), Japan (`¥10,000` + HS 61/6403/6404/4202 knitwear/footwear/leather exclusions + JCT), Canada (`CIRO` / `CUSMA` + 5% GST), & Australia (`AUD $1,000` LVIG 10% GST).**
- **Rich GitHub Step Summary:** Writes a sorted Markdown margin table directly to every Pull Request check summary and exits `1` when negative-margin (`LOSS`) SKUs exceed `max-loss-skus`.

> **Need interactive DDP repricing across 10,000+ SKUs?** Drop your Shopify or ERP catalog into **[https://dutymeter.com/bulk-csv/](https://dutymeter.com/bulk-csv/)** — runs **100% locally in browser RAM** (zero server upload of supplier COGS). Unlock unlimited SKU CSV exports with the **$9 Founder Pass** (code `FOUNDER9`).

---

## Quick Start — Copy-Paste Workflow

Save as `.github/workflows/tariff-margin-check.yml` in any Shopify theme/sync repo, Hydrogen / Next.js headless commerce monorepo, or pricing catalog repository:

```yaml
name: 2026 Cross-Border Tariff & DDP Margin Check

on:
  pull_request:
    paths:
      - "catalog/**.csv"
      - "products.csv"
      - ".github/workflows/tariff-margin-check.yml"
  workflow_dispatch:

permissions:
  contents: read

jobs:
  tariff-margin-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Audit SKUs for 2026 US Sec 321 & EU IOSS Margin Losses
        id: tariff_audit
        uses: folkkey/dutymeter-tariff-audit-action@v1
        with:
          csv-path: products.csv
          destinations: US,DE,FR,GB,JP
          default-origin: CN
          additional-us-tariff: "0.20"
          min-margin-pct: "5.0"
          max-loss-skus: "0"
```

---

## Supported CSV Formats (Zero Config Auto-Detection)

### 1. Native Shopify Product Export (`products_export.csv`)
Automatically maps `Variant SKU` (or `Handle`), `Title`, `Variant Price`, `Cost per item`, `Type` / `Product Category`, and `Country/Region of origin`, while skipping secondary image-only rows:

```csv
Handle,Title,Variant SKU,Variant Price,Cost per item,Type,Country/Region of origin,shipping_usd
essential-heavyweight-hoodie,Essential Heavyweight Hoodie,SKU-HOODIE-BLK-M,68.00,18.50,Knitted Apparel,VN,7.50
trail-runner-sneaker,Trail Runner Mesh Sneaker,SKU-SHOE-TRL-42,115.00,32.00,Athletic Sneaker,VN,9.50
usb4-docking-station,USB4 Dual-4K Docking Station,SKU-USB4-DOCK,149.00,48.00,Consumer Electronics,CN,8.00
```

### 2. Headless Commerce / ERP Catalog CSV
```csv
sku,title,origin,category,cogs_usd,retail_price_usd,shipping_usd,distinct_hs_lines
SKU-TEE-01,Organic Cotton Crew Tee,CN,apparel_knit,8.50,38.00,6.00,1
SKU-BAG-02,Full-Grain Leather Crossbody,VN,leather_bags,24.00,110.00,8.50,1
```

Supported `category` values: `apparel_knit`, `apparel_woven`, `sneakers_textile`, `leather_footwear`, `leather_bags`, `cosmetics_skincare`, `consumer_electronics`, `supplements`, `watches_jewelry`, `toys_games`, `home_kitchen`, `books_printed`, `auto_parts`, `sporting_goods` (plus per-row `custom_duty_rate` override).

---

## Action Inputs & Outputs

### Inputs

| Input | Default | Description |
| :--- | :--- | :--- |
| `csv-path` | `products.csv` | Path to product catalog CSV or Shopify export file. |
| `destinations` | `US,DE` | Comma-separated ISO-2 destinations (`US`, `EU`, any of the 27 EU Member States, `GB`, `JP`, `CA`, `AU`). |
| `default-origin` | `CN` | Fallback ISO-2 country of origin when omitted per row. |
| `default-category` | `apparel_knit` | Fallback HS product category when omitted per row. |
| `default-shipping-usd` | `6.50` | Fallback parcel shipping charge in USD when omitted per row. |
| `additional-us-tariff` | `0.20` | Additional US Section 301 / reciprocal surcharge applied to `CN`/`HK` origins unless overridden per row. |
| `min-margin-pct` | `0.0` | Minimum acceptable post-duty DDP net margin `%` (`0.0` flags money-losing negative-margin SKUs). |
| `max-loss-skus` | `0` | Maximum allowed unique SKUs falling below `min-margin-pct` before failing CI (`exit 1`). |
| `shipping-channel` | `EXPRESS_COURIER` | `EXPRESS_COURIER` (`$2.77` FY2027 automated informal MPF) or `POSTAL` (`$7.61` FY2027 CBP mail fee). Orders `> $2,500` automatically apply `$34.58–$670.86` Formal Entry Type 01 MPF (`0.3464%`). |
| `effective-date` | `2026-11-15` | `YYYY-MM-DD` clearance date (`>= 2026-07-01` activates EU `€3.00/HS` enacted flat duty; `>= 2026-11-01` activates proposed/pending `€2.00` UHF). |
| `eu-warehouse` | `false` | Set `true` for EU bonded/3PL dispatch (proposed `€0.50` UHF instead of proposed `€2.00` direct parcel UHF; pending final adoption). |
| `json-output` | `""` | Optional file path to emit the full structured JSON audit report. |

### Outputs

| Output | Description |
| :--- | :--- |
| `total-skus` | Number of valid SKUs audited from CSV. |
| `audited-routes` | Total `(SKU × Destination)` corridor calculations executed. |
| `loss-skus` | Number of unique SKUs below `min-margin-pct` in at least one target destination. |
| `loss-routes` | Number of `(SKU × Destination)` routes below `min-margin-pct`. |
| `lowest-margin-pct` | Worst DDP net margin percentage observed across the catalog. |
| `total-duty-tax-usd` | Aggregate duty + MPF/UHF + import VAT/GST across 1 unit of every audited route (`USD`). |

---

## Local CLI & Unit Tests

Run directly anywhere with Python 3.9+ (zero `pip install` needed):

```bash
python3 audit_tariffs.py \
  --csv-path examples/sample-shopify-products.csv \
  --destinations US,DE,FR,GB,JP \
  --min-margin-pct 5.0 \
  --max-loss-skus 0

# Run unit test suite
python3 -m unittest discover -s tests -v
```

---

## Ecosystem & Interactive Tools

- **[DutyMeter Bulk CSV SKU Simulator (`$9` Founder Pass — Code `FOUNDER9`)](https://dutymeter.com/bulk-csv/):** Audit & reprice entire 10,000-SKU Shopify catalogs 100% in browser RAM with zero server upload and instant DDP repricing CSV export.
- **[DutyMeter 2026–2027 Cross-Border Tariff Shock Index](https://dutymeter.com/shock-index-2026/):** Top 50 e-commerce HS6 categories ranked by US (FY2027 MPF + Sec 301) and EU (`€3/HS` enacted + `€2` proposed UHF) landed-cost shock.
- **[DutyMeter 32-Country Landed Cost Calculator](https://dutymeter.com/):** Interactive 5-language (`EN/DE/FR/ES/JA`) single-parcel landed cost, US Section 321 repeal, and EU IOSS `€3/HS` enacted flat duty (+ proposed `€2` UHF) comparator.
- **[DutyMeter Remote MCP Server](https://folkkey.github.io/dutymeter-mcp/):** Public authless Streamable-HTTP MCP server (`https://api.novaerp.vn/mcp/dutymeter`) for AI coding & commerce agents.

## Regulatory Disclaimer & License

Indicative 2026–2027 cross-border tariff, MPF/UHF, VAT/GST/JCT, and de minimis estimates for engineering and commercial margin planning. Final customs duties and taxes are assessed by the importing customs authority upon clearance. Released under the [MIT License](./LICENSE).
