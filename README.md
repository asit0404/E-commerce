# E-commerce data analysis

**Which products sell the most, when do orders peak, and how much do repeat customers contribute?** This project uses Python, Pandas and SQLite to analyse a UK online retailer's merchandise sales. It covers the 12 complete months from December 2010 to November 2011.

![Monthly net revenue, with a low in April and a November peak of £1.43 million](reports/revenue.svg)

## Explore the dashboard

[Download the project ZIP](https://github.com/asit0404/E-commerce/archive/refs/heads/main.zip), extract it and open [dashboard/dist/index.html](dashboard/dist/index.html) in a modern browser. Keep the four files in that folder together. The dashboard runs offline without Python or an account.

Choose all markets, the United Kingdom or destinations outside the UK. Switch the trend between net revenue and orders. Rank products by units or revenue. **Export CSV** downloads the monthly series, top 20 products or purchase-frequency segments for the current view and market.

## What the data shows

| Measure | Result |
| --- | ---: |
| Gross merchandise sales | £9,632,333.24 |
| Merchandise credits | £301,809.80 |
| Net merchandise revenue | £9,330,523.44 |
| Purchase invoices | 18,957 |
| Average order value before credits | £508.11 |
| Net units | 5,062,155 |
| Identified buyers | 4,293 |
| Buyers with at least two purchase invoices | 2,742 (63.9%) |

- **Volume and value have different leaders.** World War 2 Gliders Assorted Designs (84077) sold 52,384 net units, worth £13,180.92. The Regency three-tier cake stand (22423) earned £158,569.32 from 12,556 net units. Use unit rankings for replenishment and revenue rankings to assess the value at risk from stockouts.
- **Order volume drove the November peak.** November 2011 generated £1,427,121.25, up 34.4% from October. Order count rose 37.2%, from 2,005 to 2,751. Across the full period, Wednesdays from noon to 1 pm had the highest order count of any weekday-hour combination (604). These are invoice times, which may differ from checkout times.
- **Sales were concentrated among frequent buyers.** The 363 buyers with at least ten orders represented 8.5% of identified buyers and 51.2% of their gross sales. Identified buyers accounted for 85.4% of all gross sales. Anonymous orders cannot support a repeat-buyer classification.
- **The UK accounted for 84.5% of net revenue.** The Netherlands led the remaining markets with £271,751.52 from 90 orders. A small number of large orders can shift the ranking.

The results describe recorded sales. This dataset has no cost, margin, web traffic or marketing spend fields, so it cannot establish profitability, conversion or campaign impact.

## Rebuild from source

Use Python 3.12. From the extracted project folder on Windows, run the following in PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe analysis.py
.\.venv\Scripts\python.exe -W error -m unittest discover -s tests -v
```

On Linux or macOS, use the following commands.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python analysis.py
.venv/bin/python -W error -m unittest discover -s tests -v
```

The first run downloads the [UCI ZIP](https://archive.ics.uci.edu/static/public/352/online+retail.zip) and verifies the workbook SHA-256 before parsing. If the network is unavailable, supply a previously downloaded copy with `python analysis.py --archive path/to/retail.zip`. If the checksum fails, verify the file and its source before replacing the cache. The script writes a local `retail.sqlite`, chart data and reports. Use `--out another_folder` to write a separate set of generated files. The raw workbook and customer-level database stay local. The aggregate reports, dashboard and tests are included in this repository.

## How the analysis works

1. [analysis.py](analysis.py) reads the 541,909 source lines with Pandas. The final nine days in December 2011 are a partial month, so those 25,525 lines fall outside the window. Product codes must have five digits with optional trailing letters. That rule excludes charges such as postage and may exclude unusual genuine product codes.
2. Positive quantities on purchase invoices count as sales. Negative quantities on C-prefixed invoices count as credits in the month posted. The pipeline excludes incompatible signs, missing or invalid fields, zero prices and fractional pennies. Money uses integer pence. It also removes 4,978 exact duplicates among eligible rows. Without a unique line ID, some repeats may have been legitimate. Keeping them would raise net revenue by £20,423.77 to £9,350,947.21.
3. The cleaned data includes 506,073 lines, including 8,321 credits. The earliest timestamp defines the order time for 43 invoices with multiple recorded timestamps. A stock code's most frequent nonempty description supplies its product name. Missing customer IDs on 123,727 retained lines have no effect on order counts or revenue.
4. [sql/analytics.sql](sql/analytics.sql) builds order, product, buyer, market and weekday-hour summaries. Pandas independently checks net and gross amounts, units, invoice counts, identified buyers, repeat buyers and identified sales in every market. The build fails if the checks disagree. [Tests](tests/test_analysis.py) cover malformed inputs, exclusions, anonymous purchases, credits and published totals.

### Query the results

Open `retail.sqlite` in a SQLite client. Filter the market to one of `all`, `uk` or `other` when querying market-level tables. Combining all three would double count sales.

```sql
SELECT month, orders, net / 100.0 AS net_gbp
FROM monthly WHERE market = 'all' ORDER BY month;

SELECT sku, name, units, net / 100.0 AS net_gbp
FROM products WHERE market = 'all'
ORDER BY net DESC, sku LIMIT 10;

SELECT weekday, hour, orders
FROM buying_times WHERE market = 'all'
ORDER BY orders DESC LIMIT 5;
```

### Files for further analysis

The [reports](reports/) folder contains all-market CSVs. Monetary columns in these files are in **pence**. The browser's exported CSVs use pounds and label the monetary fields with `_gbp`.

| File | Contents |
| --- | --- |
| [monthly.csv](reports/monthly.csv) | Gross sales, credits, net sales, units, orders and monthly distinct buyers |
| [products.csv](reports/products.csv) | Union of the top 20 by net revenue and top 20 by net units, with overlaps shown once |
| [buying_times.csv](reports/buying_times.csv) | Nonzero order counts by weekday (Monday = 0) and hour in the source clock |
| [segments.csv](reports/segments.csv) | Identified buyers grouped by purchase frequency |
| [countries.csv](reports/countries.csv) | Net revenue, units and orders by recorded country |
| [quality.json](reports/quality.json) | Source diagnostics, exclusion counts and duplicate sensitivity |

## Data attribution

Adapted from Daqing Chen (2015), [Online Retail](https://doi.org/10.24432/C5BW33), UCI Machine Learning Repository, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The data was filtered, standardised, deduplicated and aggregated as described above.
