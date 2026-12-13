"""Build a reproducible UCI Online Retail report with Pandas and SQLite."""
import argparse
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import urllib.request
import zipfile
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
URL = "https://archive.ics.uci.edu/static/public/352/online+retail.zip"
SHA256 = "43465a06f2ccf7c8b5bd2892bc7defb52f97487934fe93b16ae4c3936424676d"
COLUMNS = ["InvoiceNo", "StockCode", "Description", "Quantity", "InvoiceDate",
           "UnitPrice", "CustomerID", "Country"]
START, STOP = "2010-12-01", "2011-12-01"


def workbook(archive):
    """Only parse the known workbook, even if the ZIP wrapper changes."""
    if not archive.exists():
        archive.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL, timeout=90) as response:
            source = response.read(32_000_000)
    else:
        source = archive.read_bytes()
    with zipfile.ZipFile(io.BytesIO(source)) as z:
        raw = z.read("Online Retail.xlsx")
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("Unexpected workbook checksum. Verify the UCI download before proceeding.")
    if not archive.exists():
        archive.write_bytes(source)
    return pd.read_excel(io.BytesIO(raw), engine="calamine",
                         dtype={k: "string" for k in ("InvoiceNo", "StockCode", "CustomerID")})


def clean(raw):
    missing = sorted(set(COLUMNS) - set(raw))
    if missing:
        raise ValueError(f"Missing fields: {missing}")
    frame = raw[COLUMNS].copy().reset_index(drop=True)
    audit = {"source_rows": len(frame), "missing_customer_raw": int(frame.CustomerID.isna().sum())}
    duplicate = frame.duplicated()
    audit["exact_duplicates_raw"] = int(duplicate.sum())
    frame.columns = ["invoice", "sku", "name", "qty", "stamp", "price", "customer", "country"]
    for col in ["invoice", "sku", "name", "customer", "country"]:
        frame[col] = frame[col].astype("string").str.strip().replace("", pd.NA)
    frame.sku = frame.sku.str.upper()
    frame.invoice = frame.invoice.str.upper()
    frame["name"] = frame["name"].str.replace(r"\s+", " ", regex=True)
    frame.country = frame.country.fillna("Unspecified")
    frame.stamp = pd.to_datetime(frame.stamp, errors="coerce")
    frame.qty = pd.to_numeric(frame.qty, errors="coerce")
    frame.price = pd.to_numeric(frame.price, errors="coerce")
    keep = pd.Series(True, index=frame.index)

    def exclude(reason, bad):
        rejected = keep & bad.fillna(True)
        audit[reason] = int(rejected.sum())
        keep.loc[rejected] = False

    exclude("bad_date", frame.stamp.isna())
    exclude("outside_window", (frame.stamp < START) | (frame.stamp >= STOP))
    exclude("non_merchandise", ~frame.sku.str.fullmatch(r"[0-9]{5}[A-Z]*"))
    exclude("invalid_invoice", ~frame.invoice.str.fullmatch(r"C?[0-9]+"))
    exclude("invalid_quantity", ~np.isfinite(frame.qty) | frame.qty.eq(0) | frame.qty.mod(1).ne(0))
    exclude("sign_conflict", frame.invoice.str.startswith("C") != frame.qty.lt(0))
    price = frame.price * 100
    exclude("invalid_price", ~np.isfinite(price) | price.le(0) | (price-price.round()).abs().gt(1e-6))
    frame = frame.loc[keep].copy()
    frame.qty = frame.qty.astype("int64")
    frame["amount"] = frame.qty * price.loc[keep].round().astype("int64")
    repeated = duplicate.loc[keep]
    audit["duplicate_net_pence"] = int(frame.loc[repeated, "amount"].sum())
    audit["duplicates_removed"] = int(repeated.sum())
    frame = frame.loc[~repeated].copy()
    if frame.empty or not frame.qty.gt(0).any():
        raise ValueError("No eligible purchase lines in the reporting period.")
    grouped = frame.groupby("invoice")
    if grouped[["country", "customer"]].nunique(dropna=False).gt(1).any().any():
        raise ValueError("An invoice has conflicting customers or countries.")
    audit["multi_timestamp_invoices"] = int(grouped.stamp.nunique().gt(1).sum())
    frame.stamp = grouped.stamp.transform("min").dt.strftime("%Y-%m-%d %H:%M:%S")
    audit["retained_rows"] = len(frame)
    audit["retained_credits"] = int(frame.qty.lt(0).sum())
    audit["retained_anonymous"] = int(frame.customer.isna().sum())
    return frame.drop(columns="price"), audit


def build_database(conn, frame):
    # Use the most frequent spelling of each product name, breaking ties alphabetically.
    names = (frame.dropna(subset=["name"]).groupby(["sku", "name"]).size()
             .reset_index(name="n").sort_values(["n", "name"], ascending=[False, True])
             .drop_duplicates("sku").set_index("sku")["name"])
    catalog = frame[["sku"]].drop_duplicates().copy()
    catalog["name"] = catalog.sku.map(names).fillna(catalog.sku)
    catalog.to_sql("catalogue", conn, index=False)
    frame.drop(columns="name").to_sql("lines", conn, index=False, chunksize=10000)
    conn.executescript((ROOT / "sql/analytics.sql").read_text(encoding="utf-8"))


def summarize(conn, frame):
    tables = {}
    for view in ("monthly", "segments", "buying_times", "products", "countries"):
        tables[view] = pd.read_sql_query(f"SELECT * FROM {view}", conn)
    result = {}
    uk = frame.country.eq("United Kingdom")
    for market, subset in [("all", frame), ("uk", frame[uk]), ("other", frame[~uk])]:
        if subset.empty:
            continue

        def select(view):
            data = tables[view]
            return data.loc[data.market.eq(market)].drop(columns="market")

        months = select("monthly").sort_values("month")
        segments = select("segments").sort_values("frequency")
        hours = select("buying_times").sort_values(["weekday", "hour"])
        countries = select("countries").sort_values(["net", "country"], ascending=[False, True])
        products = select("products")
        sales = subset[subset.qty > 0]
        frequency = sales.groupby("customer").invoice.nunique()
        # Independent Pandas calculations catch mistakes in SQL grouping and joins.
        checks = {
            "net": (subset.amount.sum(), months.net.sum(), products.net.sum(), countries.net.sum()),
            "gross": (sales.amount.sum(), months.gross.sum(), months.net.sum()+months.credits.sum()),
            "units": (subset.qty.sum(), months.units.sum(), products.units.sum(), countries.units.sum()),
            "orders": (sales.invoice.nunique(), months.orders.sum(), hours.orders.sum(), countries.orders.sum()),
            "identified": (len(frequency), segments.buyers.sum()),
            "repeat": ((frequency > 1).sum(), segments.loc[segments.frequency.ne("Once"), "buyers"].sum()),
            "known_gross": (sales.loc[sales.customer.notna(), "amount"].sum(), segments.gross.sum()),
        }
        for label, values in checks.items():
            if len(set(values)) != 1:
                raise ValueError(f"Reconciliation failed for {market} {label}: {values}")
        metrics = {label: int(values[0]) for label, values in checks.items()}
        rankings = {}
        for metric in ("net", "units"):
            top = products.sort_values([metric, "sku"], ascending=[False, True]).head(20)
            rankings[metric] = top.sku.tolist()
        selected = products[products.sku.isin(rankings["net"] + rankings["units"])].sort_values("sku")
        result[market] = dict(metrics=metrics, months=months.to_dict("records"),
                              segments=segments.to_dict("records"), hours=hours.values.tolist(),
                              countries=countries.to_dict("records"), products=selected.to_dict("records"))
    return result, tables


def revenue_chart(months):
    """Render a portable overview for readers viewing the repository on GitHub."""
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 390" role="img">',
        '<title>Monthly net merchandise revenue in British pounds</title>',
        '<rect width="1080" height="390" rx="16" fill="#f6f7fc"/>',
        '<g font-family="Segoe UI,Arial,sans-serif" fill="#1c2540">',
        '<text x="34" y="46" font-size="24" font-weight="bold">Net merchandise revenue</text>',
        '<text x="1040" y="45" font-size="17" text-anchor="end">December 2010 – November 2011</text>',
        '<path d="M34 330H1046" stroke="#d5d7ed"/>',
    ]
    peak = max(row["net"] for row in months)
    for i, row in enumerate(months):
        x = 78 + i * 84
        net = row["net"]
        y = 330 - round(216 * net / peak)
        fill = "#5141cd" if net == peak else "#9890ef"
        month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(row["month"][-2:])-1]
        parts.extend([
            f'<rect x="{x-26}" y="{y}" width="52" height="{330-y}" rx="5" fill="{fill}"/>',
            f'<text x="{x}" y="{y-12}" font-size="16" text-anchor="middle">£{net/100000:,.0f}k</text>',
            f'<text x="{x}" y="360" font-size="17" text-anchor="middle">{month}</text>',
        ])
    return "\n".join(parts + ["</g></svg>", ""])


def run(archive, output):
    frame, audit = clean(workbook(archive))
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        path = Path(tmp) / "retail.sqlite"
        with closing(sqlite3.connect(path)) as conn:
            build_database(conn, frame)
            data, tables = summarize(conn, frame)
            if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Database integrity check failed.")
        if set(data) != {"all", "uk", "other"} or any(len(s["months"]) != 12 for s in data.values()):
            raise ValueError("Expected 12 complete months for each market.")
        reports = output / "reports"
        site = output / "dashboard/dist"
        reports.mkdir(parents=True, exist_ok=True)
        site.mkdir(parents=True, exist_ok=True)
        for name, table in tables.items():
            if name == "products":
                table = pd.DataFrame(data["all"]["products"]).sort_values("net", ascending=False)
            else:
                table = table.loc[table.market.eq("all")].drop(columns="market")
            table.to_csv(reports / f"{name}.csv", index=False, lineterminator="\n")
        (reports / "quality.json").write_text(json.dumps(audit, indent=2)+"\n", encoding="utf-8")
        (reports / "revenue.svg").write_text(revenue_chart(data["all"]["months"]), encoding="utf-8")
        js = "window.RETAIL = " + json.dumps(data, ensure_ascii=True, separators=(",", ":")) + ";\n"
        (site / "data.js").write_text(js, encoding="utf-8", newline="\n")
        os.replace(path, output / "retail.sqlite")
    print(json.dumps({"quality": audit, "metrics": data["all"]["metrics"]}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=ROOT / "data/retail.zip")
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    run(args.archive, args.out)
