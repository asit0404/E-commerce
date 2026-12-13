-- Source grain: one retained merchandise line. Money stays in integer pence.
-- Each line contributes once to its market and once to the all-market total.
CREATE VIEW scoped AS
SELECT 'all' AS market, * FROM lines
UNION ALL
SELECT CASE WHEN country='United Kingdom' THEN 'uk' ELSE 'other' END, * FROM lines;

-- One row per sale invoice. Credits are dated adjustments, never extra orders.
CREATE TABLE orders AS
SELECT market, invoice, MIN(stamp) AS placed, MAX(customer) AS buyer,
       MAX(country) AS country, SUM(amount) AS gross, SUM(qty) AS units
FROM scoped WHERE qty > 0 GROUP BY market, invoice;
CREATE UNIQUE INDEX by_order ON orders(market, invoice);

CREATE VIEW buyers AS
SELECT market, buyer, COUNT(*) AS orders, SUM(gross) AS gross,
       MIN(placed) AS first_order, MAX(placed) AS last_order
FROM orders WHERE buyer IS NOT NULL GROUP BY market, buyer;

CREATE VIEW segments AS
SELECT market, CASE WHEN orders=1 THEN 'Once' WHEN orders<=4 THEN '2–4'
                    WHEN orders<=9 THEN '5–9' ELSE '10+' END AS frequency,
       COUNT(*) AS buyers, SUM(orders) AS orders, SUM(gross) AS gross
FROM buyers GROUP BY market, frequency;

CREATE VIEW monthly AS
WITH sales AS (
  SELECT market, substr(stamp,1,7) AS month,
         SUM(CASE WHEN qty>0 THEN amount ELSE 0 END) AS gross,
         SUM(CASE WHEN qty<0 THEN -amount ELSE 0 END) AS credits,
         SUM(amount) AS net, SUM(qty) AS units
  FROM scoped GROUP BY market, month
), volume AS (
  SELECT market, substr(placed,1,7) AS month, COUNT(*) AS orders,
         COUNT(DISTINCT buyer) AS buyers
  FROM orders GROUP BY market, month
)
SELECT sales.*, COALESCE(orders,0) AS orders, COALESCE(buyers,0) AS buyers
FROM sales LEFT JOIN volume USING(market,month);

-- Monday = 0. The source provides invoice time without a timezone.
CREATE VIEW buying_times AS
SELECT market, (CAST(strftime('%w',placed) AS INTEGER)+6)%7 AS weekday,
       CAST(strftime('%H',placed) AS INTEGER) AS hour, COUNT(*) AS orders
FROM orders GROUP BY market, weekday, hour;

CREATE VIEW products AS
WITH totals AS (
  SELECT market, sku, SUM(qty) AS units, SUM(amount) AS net,
         COUNT(DISTINCT CASE WHEN qty>0 THEN invoice END) AS orders
  FROM scoped GROUP BY market, sku
)
SELECT t.*, p.name FROM totals t JOIN catalogue p USING(sku);

CREATE VIEW countries AS
SELECT market, country, SUM(amount) AS net, SUM(qty) AS units,
       COUNT(DISTINCT CASE WHEN qty>0 THEN invoice END) AS orders
FROM scoped GROUP BY market, country;
