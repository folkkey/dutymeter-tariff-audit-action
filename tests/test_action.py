import json
import os
import tempfile
import unittest
from pathlib import Path

import audit_tariffs


class TestDutyMeterTariffAuditAction(unittest.TestCase):
    def test_us_section_321_repeal_informal_and_formal_mpf(self) -> None:
        # Sub-$800 CN knitted apparel: 16.5% MFN + 20% Sec 301 = 36.5% duty + FY2027 $2.77 informal MPF
        low_item = audit_tariffs.SkuRecord(
            sku="TEE-LOW-22",
            title="Budget Cotton Tee",
            origin="CN",
            category="apparel_knit",
            cogs_usd=10.00,
            retail_price_usd=22.00,
            shipping_usd=6.00,
        )
        ev_low = audit_tariffs.evaluate_route(
            low_item,
            destination="US",
            additional_us_tariff=0.20,
            min_margin_pct=0.0,
            shipping_channel="EXPRESS_COURIER",
        )
        self.assertAlmostEqual(ev_low.duty_usd, round(22.00 * 0.365, 2))
        self.assertAlmostEqual(ev_low.fee_usd, 2.77)
        self.assertTrue(ev_low.is_loss)
        self.assertLess(ev_low.net_margin_pct, 0.0)

        # Postal channel <= $2,500 uses FY2027 $7.61 CBP mail fee
        ev_postal = audit_tariffs.evaluate_route(
            low_item,
            destination="US",
            additional_us_tariff=0.20,
            min_margin_pct=0.0,
            shipping_channel="POSTAL",
        )
        self.assertAlmostEqual(ev_postal.fee_usd, 7.61)

        # > $2,500 B2B/high-ticket order triggers Formal Entry Type 01 MPF (0.3464% clamped [$34.58, $670.86])
        high_item = audit_tariffs.SkuRecord(
            sku="WATCH-LUX-3000",
            title="Chronograph Watch Batch",
            origin="DE",
            category="watches_jewelry",
            cogs_usd=900.00,
            retail_price_usd=3000.00,
            shipping_usd=35.00,
        )
        ev_formal = audit_tariffs.evaluate_route(high_item, destination="US")
        self.assertAlmostEqual(ev_formal.fee_usd, 34.58)
        self.assertFalse(ev_formal.is_loss)

        # Mid-range formal MPF ($50,000 * 0.3464% = $173.20)
        mid_formal_item = audit_tariffs.SkuRecord(
            sku="WATCH-BATCH-50K",
            title="Wholesale Watch Batch",
            origin="DE",
            category="watches_jewelry",
            cogs_usd=18000.00,
            retail_price_usd=50000.00,
            shipping_usd=250.00,
        )
        ev_mid_formal = audit_tariffs.evaluate_route(mid_formal_item, destination="US")
        self.assertAlmostEqual(ev_mid_formal.fee_usd, 173.20)

        # Max cap formal MPF ($250,000 * 0.3464% = $866 -> clamped to FY2027 $670.86)
        max_formal_item = audit_tariffs.SkuRecord(
            sku="WATCH-BATCH-250K",
            title="Enterprise Watch Container",
            origin="DE",
            category="watches_jewelry",
            cogs_usd=90000.00,
            retail_price_usd=250000.00,
            shipping_usd=1200.00,
        )
        ev_max_formal = audit_tariffs.evaluate_route(max_formal_item, destination="US")
        self.assertAlmostEqual(ev_max_formal.fee_usd, 670.86)

    def test_eu_2026_3_euro_flat_duty_and_2_euro_uhf(self) -> None:
        # EUR 30 (~$32.40) 2-HS-line parcel into Germany (19% VAT) on 2026-11-15:
        # EUR 3.00 * 2 = EUR 6.00 enacted flat duty + EUR 2.00 proposed UHF + 19% VAT on (CIF + 6 + 2)
        item = audit_tariffs.SkuRecord(
            sku="BUNDLE-2HS",
            title="2-SKU Accessory Bundle",
            origin="CN",
            category="leather_bags",
            cogs_usd=12.00,
            retail_price_usd=32.40,
            shipping_usd=5.40,
            distinct_hs_lines=2,
        )
        ev_de = audit_tariffs.evaluate_route(
            item,
            destination="DE",
            effective_date="2026-11-15",
            eu_warehouse=False,
        )
        # 6 EUR * 1.08 = $6.48 duty; 2 EUR * 1.08 = $2.16 UHF
        self.assertAlmostEqual(ev_de.duty_usd, 6.48, places=2)
        self.assertAlmostEqual(ev_de.fee_usd, 2.16, places=2)
        self.assertIn("EUR 6.00 enacted flat (2 HS)", ev_de.regime_note)
        self.assertIn("EUR 2.00 UHF (proposed)", ev_de.regime_note)

        # EU warehouse dispatch reduces proposed UHF from EUR 2.00 to EUR 0.50 ($0.54)
        ev_wh = audit_tariffs.evaluate_route(
            item,
            destination="DE",
            effective_date="2026-11-15",
            eu_warehouse=True,
        )
        self.assertAlmostEqual(ev_wh.fee_usd, 0.54, places=2)
        self.assertIn("EUR 0.50 UHF (proposed)", ev_wh.regime_note)

    def test_shopify_csv_export_and_step_summary_pass_and_fail(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        sample_csv = repo_root / "examples" / "sample-shopify-products.csv"

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            summary_file = tmp / "step_summary.md"
            output_file = tmp / "github_output.txt"
            json_file = tmp / "report.json"

            old_summary = os.environ.get("GITHUB_STEP_SUMMARY")
            old_output = os.environ.get("GITHUB_OUTPUT")
            try:
                os.environ["GITHUB_STEP_SUMMARY"] = str(summary_file)
                os.environ["GITHUB_OUTPUT"] = str(output_file)

                # Healthy sample catalog passes across US,DE,GB,JP
                rc_pass = audit_tariffs.main(
                    [
                        "--csv-path",
                        str(sample_csv),
                        "--destinations",
                        "US,DE,GB,JP",
                        "--max-loss-skus",
                        "0",
                        "--json-output",
                        str(json_file),
                    ]
                )
                self.assertEqual(rc_pass, 0)
                summary_text = summary_file.read_text(encoding="utf-8")
                self.assertIn("https://dutymeter.com/bulk-csv/", summary_text)
                self.assertIn("`PASS`", summary_text)

                outputs_text = output_file.read_text(encoding="utf-8")
                self.assertIn("total-skus=4", outputs_text)
                self.assertIn("loss-skus=0", outputs_text)

                report_data = json.loads(json_file.read_text(encoding="utf-8"))
                self.assertEqual(report_data["total_skus"], 4)
                self.assertEqual(report_data["audited_routes"], 16)

                # Now create a CSV with an underpriced negative-margin SKU and verify CI fails (rc == 1)
                bad_csv = tmp / "loss_catalog.csv"
                bad_csv.write_text(
                    "sku,title,origin,category,cogs_usd,retail_price_usd,shipping_usd\n"
                    "LOSS-TEE-01,Underpriced Fast Fashion Tee,CN,apparel_knit,11.00,18.00,6.50\n",
                    encoding="utf-8",
                )
                rc_fail = audit_tariffs.main(
                    [
                        "--csv-path",
                        str(bad_csv),
                        "--destinations",
                        "US,DE",
                        "--max-loss-skus",
                        "0",
                    ]
                )
                self.assertEqual(rc_fail, 1)
            finally:
                if old_summary is None:
                    os.environ.pop("GITHUB_STEP_SUMMARY", None)
                else:
                    os.environ["GITHUB_STEP_SUMMARY"] = old_summary
                if old_output is None:
                    os.environ.pop("GITHUB_OUTPUT", None)
                else:
                    os.environ["GITHUB_OUTPUT"] = old_output


if __name__ == "__main__":
    unittest.main()
