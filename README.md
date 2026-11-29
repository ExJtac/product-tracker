# Product Tracker — Deal Radar

Source code is available under the [MIT license](docs/LICENSE). Keep intended
source committed and pushed to the public GitHub repository. Databases,
credentials and customer data stay local and out of Git; generate demo data
with `python3 -m dealradar demo`. Bidlark remains a separate private product.

Product Tracker's Deal Radar finds online-buyable products whose current price is far below the normal price displayed by the retailer. The default “super sale” cutoff is 50% off. It also recognizes likely pricing mistakes—such as a `$29.98` item suddenly appearing at `$2.98`.

The MVP includes:

- SQLite price history with store/location awareness
- anomaly scoring from history, advertised price, matching products, and sibling variants
- special detection for likely decimal-shift errors
- a generic collector for permitted product pages publishing Schema.org JSON-LD
- authorized CSV, TSV, and JSON product-feed imports
- online-purchase filtering with market ZIP `79938`
- super-sale ranking by advertised percentage off
- Discord or generic JSON webhook alerts
- a dependency-free local dashboard
- a dashboard form for checking candidates from any retailer or shopping assistant
- a realistic Lowe's-style pricing glitch demo

## Quick start

Python 3.10 or newer is required. From this folder:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
dealradar demo
dealradar serve --db dealradar-demo.db
```

Then visit [http://127.0.0.1:8787](http://127.0.0.1:8787).

Click **+ Add candidate** to enter a product name, link, current price, and displayed
regular price from Lowe's, Home Depot, Walmart, Amazon, or another retailer. The
candidate is saved to price history and appears on the radar when it meets the
configured discount cutoff.

## Live Best Buy deals

Best Buy is the quickest official live source to enable. Get a free key from the
[Best Buy Developer Portal](https://developer.bestbuy.com/), paste it into the
**Best Buy sale feed** panel, and click **Scan live deals**. The tracker queries
online sale items, imports products at least 50% off, and ranks them immediately.

The API key is stored only in `.dealradar-secrets.json` on this computer, with
private file permissions, and is ignored by Git. Best Buy catalog observations
are automatically removed after 72 hours to comply with the API's content-retention
limit. The dashboard attributes Best Buy as the source and uses its returned links.

You can also run it without installing:

```bash
python3 -m dealradar demo
python3 -m dealradar serve --db dealradar-demo.db
```

## Lowe's setup

Lowe's current website terms prohibit automated retrieval and data mining, so direct Lowe's scraping is intentionally disabled. Product Tracker accepts an approved retailer or affiliate feed instead.

The included configuration prioritizes online purchases and uses ZIP `79938` for market context:

```json
{
  "market_zip": "79938",
  "online_only": true,
  "minimum_score": 40,
  "minimum_discount_percent": 50
}
```

Once an approved feed is available, import it with:

```bash
dealradar import-feed path/to/lowes-products.csv
```

Known pickup-only/store-only items are skipped. Products with confirmed shipping or delivery are marked as online purchases; products without an explicit fulfillment field remain visible as “Verify online.” The dashboard shows only products at least 50% below the retailer's displayed normal price. Re-importing the feed also builds a historical baseline.

A fictional sample verifies the workflow without retrieving Lowe's website data:

```bash
dealradar import-feed examples/approved-lowes-feed-sample.csv --db product-tracker.db
dealradar serve --db product-tracker.db
```

Lowe's official Creator Program can provide affiliate links for online purchases. Program access and any available export/feed capabilities remain subject to Lowe's approval and program terms: [Lowe's Creator Program](https://www.lowes.com/l/creator/joinlowescreator).

## Scan permitted product pages

For retailer pages that expose standard Schema.org Product data and permit automated monitoring:

```bash
dealradar scan \
  "https://retailer.example/product/one" \
  "https://retailer.example/product/two"
```

Repeated scans build the price history that makes anomaly detection more accurate. Retailers can vary price and inventory by store or ZIP code, so record that scope explicitly. Do not use this command for Lowe's.

```bash
dealradar scan --location "80525" "https://retailer.example/product/one"
```

To alert a Discord channel when the score reaches 40:

```bash
dealradar scan \
  --webhook "YOUR_DISCORD_WEBHOOK_URL" \
  "https://permitted-retailer.example/product/one"
```

## Import observations

Custom approved sources can normalize results into this format:

```json
[
  {
    "retailer": "Example Store",
    "product_id": "12345",
    "title": "Passage Door Knob",
    "category": "Door Hardware",
    "price": 2.98,
    "regular_price": 29.98,
    "url": "https://retailer.example/product/12345",
    "location": "80525",
    "model_number": "MODEL-ABC",
    "variant_group": "classic-knobs",
    "in_stock": true,
    "online_available": true
  }
]
```

Import it with:

```bash
dealradar import observations.json
```

Prices use decimal rounding to the nearest cent (half up) consistently across
manual entry, JSON imports, approved feeds and retailer collectors. Plain amounts,
scientific notation, and correctly grouped USD prices such as `$1,299.99` are
accepted. Malformed text, invalid comma grouping, negative amounts, nonfinite
values and amounts too large to store are rejected rather than turned into deals.
If using `price_cents` or `regular_price_cents`, provide JSON integers; fractional
cents, booleans and strings are rejected. An explicit zero price stays zero.

## Scoring

The score is deliberately explainable. Deal Radar looks for:

- at least an 18% drop from the product's historical median
- at least a 20% advertised discount
- a gap from recent prices for the same model at other retailers
- a gap from sibling colors, sizes, or finishes
- a current price approximately one-tenth of the normal price

Scores of 40–59 are **notable**, 60–84 are **excellent**, and 85–100 are **urgent**. Out-of-stock results are heavily downgraded, and zero-dollar results are treated cautiously because they often indicate bad parsing.

## Tests

The [public test workflow](https://github.com/ExJtac/product-tracker/actions/workflows/tests.yml)
runs on Python 3.10 and 3.13 for main-branch pushes and pull requests. The tests
use synthetic retailer responses and temporary databases; no API key is needed.

```bash
python3 -m unittest discover -s tests -v
```

## Responsible collection

Use official APIs, affiliate feeds, or retailer-approved data sources. Before enabling automated collection, review each retailer's current terms, robots rules, rate limits, and API requirements. Keep request rates modest, identify the collector honestly, and never attempt to bypass access controls. Prices and availability should always be verified on the retailer's page before purchase.

## Next build step

The anomaly engine is retailer-independent. The next milestone is connecting the user's approved Lowe's Creator/affiliate export, then scheduling imports and deduplicating alerts. Home Depot and Amazon should likewise use approved product-data routes.
