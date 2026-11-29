from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .alerts import format_alert, send_webhook
from .collectors import ApprovedFeedCollector, JsonLdCollector
from .dashboard import serve
from .database import PriceDatabase
from .demo import seed_demo
from .models import PriceObservation, utc_now
from .service import DealRadar
from .settings import ProductTrackerSettings


def _database(path: str) -> PriceDatabase:
    return PriceDatabase(Path(path).expanduser())


def _print_result(signal) -> None:
    print(format_alert(signal) if signal.is_deal else f"• NORMAL ({signal.score}/100) — {signal.observation.title} at ${signal.observation.price:,.2f}")
    print()


def command_demo(args: argparse.Namespace) -> int:
    database = _database(args.db)
    if database.count():
        print(f"{args.db} already contains data; displaying its latest scores without adding duplicates.\n")
        signals = DealRadar(database).current_deals(minimum_score=0)
    else:
        results = seed_demo(database)
        signals = [result.signal for result in results]
    for signal in sorted(signals, key=lambda item: item.score, reverse=True):
        _print_result(signal)
    print(f"Saved {database.count()} price observations to {args.db}")
    print(f"Run: dealradar serve --db {args.db}")
    return 0


def command_scan(args: argparse.Namespace) -> int:
    database = _database(args.db)
    collector = JsonLdCollector(args.urls, location=args.location)
    radar = DealRadar(database)
    exit_code = 0
    for url in args.urls:
        try:
            result = radar.observe(collector.collect_one(url))
            _print_result(result.signal)
            if args.webhook and result.signal.is_deal:
                send_webhook(result.signal, args.webhook, kind=args.webhook_kind)
        except Exception as error:
            print(f"Could not scan {url}: {error}", file=sys.stderr)
            exit_code = 1
    return exit_code


def _observation_from_dict(item: dict) -> PriceObservation:
    price_cents = item.get("price_cents")
    if price_cents is None:
        price_cents = round(float(item["price"]) * 100)
    regular_cents = item.get("regular_price_cents")
    if regular_cents is None and item.get("regular_price") is not None:
        regular_cents = round(float(item["regular_price"]) * 100)
    observed_at = item.get("observed_at")
    return PriceObservation(
        retailer=str(item["retailer"]),
        product_id=str(item["product_id"]),
        title=str(item["title"]),
        price_cents=int(price_cents),
        regular_price_cents=int(regular_cents) if regular_cents is not None else None,
        category=str(item.get("category", "Uncategorized")),
        currency=str(item.get("currency", "USD")),
        url=str(item["url"]),
        observed_at=datetime.fromisoformat(observed_at) if observed_at else utc_now(),
        in_stock=bool(item.get("in_stock", True)),
        online_available=(
            bool(item["online_available"])
            if item.get("online_available") is not None
            else None
        ),
        location=str(item.get("location", "online")),
        model_number=(str(item["model_number"]) if item.get("model_number") else None),
        variant_group=(str(item["variant_group"]) if item.get("variant_group") else None),
    )


def command_import(args: argparse.Namespace) -> int:
    database = _database(args.db)
    radar = DealRadar(database)
    payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
    items = payload if isinstance(payload, list) else payload.get("observations", [])
    for item in items:
        result = radar.observe(_observation_from_dict(item))
        _print_result(result.signal)
    print(f"Imported {len(items)} observations; database now has {database.count()} records.")
    return 0


def command_import_feed(args: argparse.Namespace) -> int:
    settings = ProductTrackerSettings.load(args.config)
    location = args.location or settings.market_zip
    database = _database(args.db)
    radar = DealRadar(database)
    collector = ApprovedFeedCollector(
        args.file,
        retailer=args.retailer,
        location=location,
    )
    observations = collector.collect()
    skipped_store_only = 0
    results = []
    for observation in observations:
        if settings.online_only and observation.online_available is False:
            skipped_store_only += 1
            continue
        results.append(radar.observe(observation))

    deals = [
        result.signal
        for result in results
        if result.signal.score >= settings.minimum_score
        and result.observation.advertised_discount_percent is not None
        and result.observation.advertised_discount_percent
        >= settings.minimum_discount_percent
    ]
    for signal in sorted(deals, key=lambda item: item.score, reverse=True):
        _print_result(signal)
        if args.webhook:
            send_webhook(signal, args.webhook, kind=args.webhook_kind)
    print(
        f"Imported {len(results)} {args.retailer} products for market {location}; "
        f"found {len(deals)} deal signals."
    )
    if skipped_store_only:
        print(f"Skipped {skipped_store_only} known store-only products.")
    return 0


def command_serve(args: argparse.Namespace) -> int:
    settings = ProductTrackerSettings.load(args.config)
    serve(
        _database(args.db),
        host=args.host,
        port=args.port,
        minimum_discount_percent=settings.minimum_discount_percent,
        market_zip=settings.market_zip,
        secrets_path=args.secrets,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dealradar", description="Track prices and detect unusually strong deals.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo = subparsers.add_parser("demo", help="Load and score a realistic pricing-glitch scenario")
    demo.add_argument("--db", default="dealradar-demo.db", help="SQLite database path")
    demo.set_defaults(func=command_demo)

    scan = subparsers.add_parser("scan", help="Scan product pages with Schema.org Product data")
    scan.add_argument("urls", nargs="+", help="Product page URLs")
    scan.add_argument("--db", default="dealradar.db", help="SQLite database path")
    scan.add_argument("--location", default="online", help="Store, ZIP code, or online scope")
    scan.add_argument("--webhook", help="Optional alert webhook URL")
    scan.add_argument("--webhook-kind", choices=("discord", "json"), default="discord")
    scan.set_defaults(func=command_scan)

    importer = subparsers.add_parser("import", help="Import normalized observations from JSON")
    importer.add_argument("file", help="JSON file containing an array of observations")
    importer.add_argument("--db", default="dealradar.db", help="SQLite database path")
    importer.set_defaults(func=command_import)

    feed = subparsers.add_parser(
        "import-feed",
        help="Import an approved retailer or affiliate product feed",
    )
    feed.add_argument("file", help="Authorized CSV, TSV, or JSON feed")
    feed.add_argument("--retailer", default="Lowe's")
    feed.add_argument("--db", default="product-tracker.db", help="SQLite database path")
    feed.add_argument("--config", default="product-tracker.json")
    feed.add_argument("--location", help="Market ZIP; defaults to configuration")
    feed.add_argument("--webhook", help="Optional alert webhook URL")
    feed.add_argument("--webhook-kind", choices=("discord", "json"), default="discord")
    feed.set_defaults(func=command_import_feed)

    dashboard = subparsers.add_parser("serve", help="Open the local deal dashboard")
    dashboard.add_argument("--db", default="product-tracker.db", help="SQLite database path")
    dashboard.add_argument("--config", default="product-tracker.json")
    dashboard.add_argument("--host", default="127.0.0.1")
    dashboard.add_argument("--port", type=int, default=8787)
    dashboard.add_argument("--secrets", default=".dealradar-secrets.json")
    dashboard.set_defaults(func=command_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
