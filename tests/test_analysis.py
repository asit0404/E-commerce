import json
import sqlite3
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from analysis import COLUMNS, ROOT, build_database, clean, summarize, workbook


def item(invoice="100", sku="12345", qty=2, price=1.25, customer="A",
         country="United Kingdom", stamp="2011-06-01 12:00:00", name="Gift"):
    return [invoice, sku, name, qty, pd.Timestamp(stamp), price, customer, country]


def process(rows):
    return clean(pd.DataFrame(rows, columns=COLUMNS))


class RetailTests(unittest.TestCase):
    def test_duplicate_after_eligibility_filter(self):
        lines, audit = process([item(), item(), item(sku="POST"), item(price=0),
                                item(qty=0), item(price=0.001), item(qty=1.5)])
        self.assertEqual(lines.amount.tolist(), [250])
        self.assertEqual(audit["duplicates_removed"], 1)
        self.assertEqual(audit["duplicate_net_pence"], 250)
        self.assertEqual(audit["invalid_price"], 2)
        self.assertEqual(audit["invalid_quantity"], 2)

    def test_window_includes_start_excludes_partial_month(self):
        lines, audit = process([item(stamp="2010-12-01"), item("200", stamp="2011-11-30 23:59:59"),
                                item("300", stamp="2011-12-01"), item("400", stamp="2010-11-30")])
        self.assertEqual(len(lines), 2)
        self.assertEqual(audit["outside_window"], 2)

    def test_invalid_signs_and_non_numeric_inputs(self):
        rows = [item(), item("C200", qty=5), item("300", qty=-3), item("400", price="bad"),
                item("500", qty="bad"), item("600", sku=None)]
        lines, audit = process(rows)
        self.assertEqual(len(lines), 1)
        self.assertEqual(audit["sign_conflict"], 2)

    def test_no_valid_orders_or_columns(self):
        with self.assertRaisesRegex(ValueError, "No eligible"):
            process([item("C1", qty=-1)])
        with self.assertRaisesRegex(ValueError, "Missing"):
            clean(pd.DataFrame())

    def test_conflicting_invoice_details_are_rejected(self):
        for row in [item(customer="B"), item(country="France")]:
            with self.assertRaisesRegex(ValueError, "conflicting"):
                process([item(), row])

    def test_order_grain_credits_anonymous_and_repeats(self):
        rows = [item(), item(sku="23456", price=0.10, stamp="2011-06-01 12:01:00"),
                item("200"), item("C201", qty=-1, stamp="2011-07-01"),
                item("300", customer=None, country="France")]
        lines, audit = process(rows)
        with closing(sqlite3.connect(":memory:")) as conn:
            build_database(conn, lines)
            data, _ = summarize(conn, lines)
        self.assertEqual(audit["multi_timestamp_invoices"], 1)
        self.assertEqual(data["all"]["metrics"], dict(net=645, gross=770, units=7,
                                                      orders=3, identified=1, repeat=1, known_gross=520))
        self.assertEqual(data["all"]["months"][1]["orders"], 0)
        self.assertEqual(data["all"]["months"][1]["net"], -125)
        self.assertEqual(data["other"]["metrics"]["identified"], 0)
        self.assertEqual(data["uk"]["hours"], [[2, 12, 2]])

    def test_bad_workbook_hash(self):
        with TemporaryDirectory() as folder:
            file = Path(folder) / "bad.zip"
            with zipfile.ZipFile(file, "w") as z:
                z.writestr("Online Retail.xlsx", b"changed")
            with self.assertRaisesRegex(ValueError, "checksum"):
                workbook(file)

    def test_published_totals_match_csv_and_market_splits(self):
        script = (ROOT / "dashboard/dist/data.js").read_text(encoding="utf-8")
        data = json.loads(script.removeprefix("window.RETAIL = ").strip().removesuffix(";"))
        months = pd.read_csv(ROOT / "reports/monthly.csv")
        totals = data["all"]["metrics"]
        self.assertEqual(totals["net"], 933052344)
        self.assertEqual(totals["orders"], 18957)
        self.assertEqual(len(months), 12)
        for column in ("net", "orders", "units", "gross"):
            self.assertEqual(totals[column], months[column].sum())
            self.assertEqual(totals[column], data["uk"]["metrics"][column]+data["other"]["metrics"][column])
        for group in data.values():
            self.assertGreaterEqual(len(group["products"]), 20)
            self.assertEqual(group["metrics"]["orders"], sum(r[2] for r in group["hours"]))
            self.assertEqual(group["metrics"]["net"], sum(r["net"] for r in group["countries"]))

    def test_quality_accounting(self):
        q = json.loads((ROOT / "reports/quality.json").read_text(encoding="utf-8"))
        reasons = ["bad_date", "outside_window", "non_merchandise", "invalid_invoice",
                   "invalid_quantity", "sign_conflict", "invalid_price", "duplicates_removed"]
        self.assertEqual(q["source_rows"], q["retained_rows"]+sum(q[k] for k in reasons))


if __name__ == "__main__":
    unittest.main()
