from __future__ import annotations

import hashlib
import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .collectors import BestBuyAPIError, BestBuyCollector
from .database import PriceDatabase
from .models import PriceObservation, utc_now
from .secrets import LocalSecrets
from .service import DealRadar


PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Deal Radar</title>
  <style>
    :root { color-scheme: dark; --bg:#080c12; --panel:#101722; --muted:#8c9aaa; --line:#243041; --green:#63e6a5; --amber:#ffc857; --red:#ff6b6b; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:Inter,ui-sans-serif,system-ui,-apple-system,sans-serif; background:radial-gradient(circle at 12% 0%,#17243a 0,transparent 33%),var(--bg); color:#eef5fb; min-height:100vh; }
    main { width:min(1120px,92vw); margin:0 auto; padding:54px 0 80px; }
    header { display:flex; justify-content:space-between; align-items:end; gap:24px; margin-bottom:34px; }
    h1 { margin:0; font-size:clamp(2.3rem,6vw,4.6rem); line-height:.88; letter-spacing:-.07em; }
    .eyebrow { color:var(--green); text-transform:uppercase; letter-spacing:.18em; font-weight:800; font-size:.75rem; margin-bottom:12px; }
    .subtitle { color:var(--muted); max-width:540px; margin:18px 0 0; }
    .pulse { display:flex; align-items:center; gap:9px; color:var(--muted); white-space:nowrap; }
    .dot { width:10px; height:10px; border-radius:50%; background:var(--green); box-shadow:0 0 18px var(--green); }
    .toolbar { display:flex; gap:10px; flex-wrap:wrap; margin-bottom:24px; }
    button { border:1px solid var(--line); color:#dbe5ee; background:#101722cc; padding:9px 14px; border-radius:999px; cursor:pointer; }
    button.active { background:#eafbf3; color:#0d2a1c; border-color:#eafbf3; }
    button:disabled { opacity:.45; cursor:not-allowed; }
    .add-button { margin-left:auto; border-color:#4b8068; color:var(--green); }
    .source-panel { display:flex; align-items:center; justify-content:space-between; gap:24px; margin:0 0 24px; padding:20px 22px; border:1px solid #294f43; border-radius:20px; background:linear-gradient(135deg,#10231d,#0c1516); }
    .source-panel h2 { margin:3px 0 4px; max-width:none; }
    .source-panel p { margin:0; color:var(--muted); font-size:.86rem; }
    .source-kicker { color:var(--green); text-transform:uppercase; letter-spacing:.14em; font-size:.68rem; font-weight:900; }
    .source-actions { min-width:min(100%,430px); display:flex; justify-content:flex-end; align-items:center; gap:9px; flex-wrap:wrap; }
    .key-row { display:flex; gap:8px; flex:1 1 100%; }
    .key-row input { margin:0; min-width:180px; }
    .source-status { flex:1 1 100%; color:var(--muted); font-size:.8rem; text-align:right; }
    .source-status.success { color:var(--green); }
    .source-status.error { color:var(--red); }
    .hidden { display:none !important; }
    .entry { display:none; margin:0 0 24px; padding:22px; border:1px solid var(--line); border-radius:20px; background:#0d141ee8; }
    .entry.open { display:block; }
    .entry h2 { margin:0 0 5px; max-width:none; }
    .entry p { margin:0 0 18px; color:var(--muted); }
    form { display:grid; grid-template-columns:repeat(12,1fr); gap:12px; }
    label { grid-column:span 4; color:var(--muted); font-size:.78rem; }
    label.wide { grid-column:span 8; }
    label.full { grid-column:1/-1; }
    label.check { display:flex; align-items:center; gap:8px; color:#dbe5ee; }
    input,select { width:100%; margin-top:6px; border:1px solid var(--line); background:#080d14; color:#eef5fb; border-radius:10px; padding:11px 12px; font:inherit; }
    input[type=checkbox] { width:auto; margin:0; accent-color:var(--green); }
    .form-actions { grid-column:1/-1; display:flex; align-items:center; gap:14px; }
    .save { background:var(--green); color:#09261a; border-color:var(--green); font-weight:800; }
    #form-status { color:var(--muted); font-size:.86rem; }
    #form-status.success { color:var(--green); }
    #form-status.error { color:var(--red); }
    #grid { display:grid; grid-template-columns:repeat(12,1fr); gap:16px; }
    .card { grid-column:span 6; position:relative; overflow:hidden; background:linear-gradient(145deg,#131c29,#0d131c); border:1px solid var(--line); border-radius:20px; padding:22px; min-height:230px; transition:.2s transform,.2s border-color; }
    .card:hover { transform:translateY(-3px); border-color:#41546d; }
    .card.urgent { border-color:#7e363c; background:linear-gradient(145deg,#28161c,#10131a); }
    .topline { display:flex; justify-content:space-between; gap:16px; align-items:start; }
    .badge { font-size:.7rem; letter-spacing:.1em; text-transform:uppercase; font-weight:900; padding:7px 9px; border-radius:8px; color:#082418; background:var(--green); }
    .urgent .badge { color:#300d12; background:var(--red); }
    .excellent .badge { color:#2c1b00; background:var(--amber); }
    .score { color:var(--muted); font-variant-numeric:tabular-nums; }
    h2 { font-size:1.25rem; line-height:1.25; margin:22px 0 10px; max-width:85%; }
    .retailer { color:var(--muted); font-size:.86rem; }
    .online { color:var(--green); }
    .unverified { color:var(--amber); }
    .bottom { display:flex; justify-content:space-between; align-items:end; gap:14px; margin-top:24px; }
    .price { font-size:2.1rem; font-weight:850; letter-spacing:-.05em; }
    .regular { color:var(--muted); text-decoration:line-through; margin-left:7px; }
    a { color:#dceaf6; text-decoration:none; border-bottom:1px solid #65768a; padding-bottom:2px; }
    .reason { color:#aebbc8; font-size:.83rem; line-height:1.45; margin-top:14px; }
    .empty { grid-column:1/-1; border:1px dashed var(--line); border-radius:20px; color:var(--muted); padding:70px 30px; text-align:center; }
    footer { display:flex; justify-content:space-between; align-items:center; gap:18px; color:#566577; font-size:.78rem; margin-top:28px; }
    footer img { height:30px; width:auto; opacity:.82; }
    @media (max-width:720px) { header,.source-panel,footer { align-items:start; flex-direction:column; } .source-actions { width:100%; justify-content:flex-start; } .source-status { text-align:left; } .card { grid-column:span 12; } label,label.wide { grid-column:1/-1; } .add-button { margin-left:0; } }
  </style>
</head>
<body><main>
  <header><div><div class="eyebrow">Online super-sale tracker</div><h1>DEAL<br>RADAR</h1><p class="subtitle">Online-buyable products at least 50% below the displayed normal price.</p></div><div class="pulse"><span class="dot"></span><span id="status">Scanning database</span></div></header>
  <section class="source-panel"><div><div class="source-kicker">Live source</div><h2>Best Buy sale feed</h2><p>Near-real-time online prices through the official product API.</p></div><div class="source-actions"><div class="key-row" id="key-row"><input id="bestbuy-key" type="password" autocomplete="off" placeholder="Paste Best Buy API key"><button id="save-key">Save key</button></div><button class="save" id="scan-bestbuy" disabled>Scan live deals</button><span class="source-status" id="source-status"><a href="https://developer.bestbuy.com/" target="_blank" rel="noreferrer">Get a free API key ↗</a></span></div></section>
  <div class="toolbar"><button class="active" data-filter="all">All signals</button><button data-filter="urgent">Urgent</button><button data-filter="excellent">Excellent</button><button data-filter="notable">Notable</button><button class="add-button" id="add-toggle">+ Add candidate</button></div>
  <section class="entry" id="entry"><h2>Check a deal candidate</h2><p>Enter the prices shown by any retailer or shopping assistant. Deal Radar will calculate and rank the discount.</p>
    <form id="candidate-form">
      <label>Retailer<select name="retailer" required><option>Lowe's</option><option>Home Depot</option><option>Walmart</option><option>Amazon</option><option>Other</option></select></label>
      <label class="wide">Product name<input name="title" required maxlength="300" placeholder="20V cordless drill kit"></label>
      <label>Current price<input name="price" required inputmode="decimal" placeholder="2.98"></label>
      <label>Regular / was price<input name="regular_price" required inputmode="decimal" placeholder="29.98"></label>
      <label>Category<input name="category" maxlength="100" placeholder="Tools"></label>
      <label class="full">Product link<input name="url" required type="url" maxlength="2000" placeholder="https://..."></label>
      <label class="full check"><input name="online_available" type="checkbox" checked> Available for shipping or delivery</label>
      <div class="form-actions"><button class="save" type="submit">Check and save</button><span id="form-status"></span></div>
    </form>
  </section>
  <section id="grid"><div class="empty">Loading signals…</div></section>
  <footer><span>Prices and availability can change. Verify the retailer page before purchasing. Best Buy feed data expires after 72 hours.</span><a href="https://developer.bestbuy.com/" target="_blank" rel="noreferrer"><img src="https://developer.bestbuy.com/images/bestbuy-logo.png" alt="Best Buy Developer API"></a></footer>
</main>
<script>
let deals=[]; let filter='all'; let minimumDiscount=50;
const money=c=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD'}).format(c/100);
function safeUrl(value){try{const url=new URL(value);return ['http:','https:'].includes(url.protocol)?url.href:'#';}catch{return '#';}}
function render(){const visible=filter==='all'?deals:deals.filter(d=>d.severity===filter); const grid=document.querySelector('#grid'); if(!visible.length){grid.innerHTML=`<div class="empty">No online super sales above ${minimumDiscount}% yet. Add a candidate or keep watching.</div>`; return;} grid.innerHTML=visible.map(d=>`<article class="card ${d.severity}"><div class="topline"><span class="badge">${d.discount_percent}% OFF</span><span class="score">Score ${d.score} · ${d.confidence}% confidence</span></div><h2>${escapeHtml(d.title)}</h2><div class="retailer">${escapeHtml(d.retailer)} · ${escapeHtml(d.category)} · <span class="${d.online_available===true?'online':'unverified'}">${d.online_available===true?'Online purchase':'Verify online'}</span></div><div class="reason">${d.reasons.map(escapeHtml).join(' · ')}</div><div class="bottom"><div><span class="price">${money(d.price_cents)}</span>${d.regular_price_cents?`<span class="regular">${money(d.regular_price_cents)}</span>`:''}</div><a href="${safeUrl(d.url)}" target="_blank" rel="noreferrer">View deal ↗</a></div></article>`).join('');}
function escapeHtml(v){return String(v).replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));}
function setSource(configured){document.querySelector('#key-row').classList.toggle('hidden',configured);document.querySelector('#scan-bestbuy').disabled=!configured;if(configured&&!document.querySelector('#source-status').classList.contains('error'))document.querySelector('#source-status').textContent='API key saved locally · ready to scan';}
document.querySelectorAll('button[data-filter]').forEach(b=>b.onclick=()=>{document.querySelectorAll('button[data-filter]').forEach(x=>x.classList.remove('active'));b.classList.add('active');filter=b.dataset.filter;render();});
document.querySelector('#add-toggle').onclick=()=>document.querySelector('#entry').classList.toggle('open');
async function refresh(){const response=await fetch('/api/deals');if(!response.ok)throw new Error('Could not load database');const data=await response.json();deals=data.deals;minimumDiscount=data.minimum_discount_percent;setSource(data.sources.best_buy.configured);document.querySelector('.subtitle').textContent=`Online-buyable products at least ${minimumDiscount}% below the displayed normal price for market ${data.market_zip}.`;document.querySelector('#status').textContent=`${data.observations} observations tracked`;render();}
document.querySelector('#save-key').onclick=async()=>{const status=document.querySelector('#source-status');const apiKey=document.querySelector('#bestbuy-key').value.trim();status.className='source-status';status.textContent='Saving key locally…';try{const response=await fetch('/api/sources/bestbuy/key',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({api_key:apiKey})});const data=await response.json();if(!response.ok)throw new Error(data.error||'Could not save key');document.querySelector('#bestbuy-key').value='';status.className='source-status success';status.textContent='API key saved locally · ready to scan';setSource(true);}catch(error){status.className='source-status error';status.textContent=error.message;}};
document.querySelector('#scan-bestbuy').onclick=async()=>{const button=document.querySelector('#scan-bestbuy');const status=document.querySelector('#source-status');button.disabled=true;status.className='source-status';status.textContent='Scanning the live Best Buy sale feed…';try{const response=await fetch('/api/sources/bestbuy/scan',{method:'POST'});const data=await response.json();if(!response.ok)throw new Error(data.error||'Live scan failed');status.className='source-status success';status.textContent=`Scan complete · ${data.products_found} qualifying products found`;await refresh();}catch(error){status.className='source-status error';status.textContent=error.message;}finally{button.disabled=false;}};
document.querySelector('#candidate-form').onsubmit=async event=>{event.preventDefault();const status=document.querySelector('#form-status');status.className='';status.textContent='Checking…';const form=new FormData(event.currentTarget);const payload=Object.fromEntries(form.entries());payload.online_available=form.has('online_available');try{const response=await fetch('/api/candidates',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const data=await response.json();if(!response.ok)throw new Error(data.error||'Could not save candidate');status.className='success';status.textContent=data.qualifies?`${data.deal.discount_percent}% off — added to the radar.`:`Saved, but ${data.deal.discount_percent||0}% off does not meet the ${data.minimum_discount_percent}% super-sale cutoff.`;await refresh();}catch(error){status.className='error';status.textContent=error.message;}};
refresh().catch(()=>{document.querySelector('#status').textContent='Could not load database';});
</script></body></html>"""


def _money_to_cents(value: object, field: str) -> int:
    try:
        amount = Decimal(str(value).replace("$", "").replace(",", "").strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be a valid price") from None
    if not amount.is_finite() or amount < 0:
        raise ValueError(f"{field} must be zero or greater")
    return int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def candidate_observation(payload: dict, *, location: str) -> PriceObservation:
    retailer = str(payload.get("retailer", "")).strip()
    title = str(payload.get("title", "")).strip()
    url = str(payload.get("url", "")).strip()
    if not retailer or not title or not url:
        raise ValueError("Retailer, product name, and product link are required")
    parsed_url = urlparse(url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("Product link must start with http:// or https://")
    price_cents = _money_to_cents(payload.get("price"), "Current price")
    regular_price_cents = _money_to_cents(
        payload.get("regular_price"), "Regular price"
    )
    if regular_price_cents <= price_cents:
        raise ValueError("Regular price must be higher than the current price")
    identity = f"{retailer}\n{url}\n{title}".encode("utf-8")
    product_id = str(payload.get("product_id", "")).strip() or hashlib.sha256(
        identity
    ).hexdigest()[:20]
    return PriceObservation(
        retailer=retailer[:100],
        product_id=product_id[:200],
        title=title[:300],
        category=str(payload.get("category", "Uncategorized")).strip()[:100]
        or "Uncategorized",
        price_cents=price_cents,
        regular_price_cents=regular_price_cents,
        url=url[:2000],
        online_available=bool(payload.get("online_available", True)),
        location=location,
    )


def _signal_dict(signal):
    observation = signal.observation
    return {
        "retailer": observation.retailer,
        "product_id": observation.product_id,
        "title": observation.title,
        "category": observation.category,
        "price_cents": observation.price_cents,
        "regular_price_cents": observation.regular_price_cents,
        "url": observation.url,
        "observed_at": observation.observed_at.isoformat(),
        "online_available": observation.online_available,
        "discount_percent": observation.advertised_discount_percent,
        "score": signal.score,
        "severity": signal.severity,
        "confidence": signal.confidence,
        "reasons": list(signal.reasons),
    }


def serve(
    database: PriceDatabase,
    host: str = "127.0.0.1",
    port: int = 8787,
    *,
    minimum_discount_percent: int = 50,
    market_zip: str = "online",
    secrets_path: str = ".dealradar-secrets.json",
) -> None:
    radar = DealRadar(database)
    secrets = LocalSecrets(secrets_path)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == "/":
                body = PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
            elif path == "/api/deals":
                body = json.dumps(
                    {
                        "deals": [
                            _signal_dict(signal)
                            for signal in radar.current_deals(
                                online_only=True,
                                minimum_discount_percent=minimum_discount_percent,
                            )
                        ],
                        "observations": database.count(),
                        "minimum_discount_percent": minimum_discount_percent,
                        "market_zip": market_zip,
                        "sources": {
                            "best_buy": {
                                "configured": bool(secrets.get("best_buy_api_key"))
                            }
                        },
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
            else:
                body = b"Not found"
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                if path == "/api/sources/bestbuy/key":
                    payload = self._read_json()
                    secrets.set("best_buy_api_key", str(payload.get("api_key", "")))
                    self._json_response(200, {"configured": True})
                    return
                if path == "/api/sources/bestbuy/scan":
                    api_key = secrets.get("best_buy_api_key")
                    if not api_key:
                        raise ValueError("Save a Best Buy API key first")
                    cutoff = utc_now() - timedelta(hours=72)
                    expired = database.delete_before("Best Buy", cutoff)
                    observations = BestBuyCollector(
                        api_key, location=market_zip
                    ).collect(minimum_discount_percent=minimum_discount_percent)
                    results = radar.observe_many(observations)
                    self._json_response(
                        200,
                        {
                            "products_found": len(results),
                            "expired_records_removed": expired,
                            "observations": database.count(),
                        },
                    )
                    return
                if path != "/api/candidates":
                    self._json_response(404, {"error": "Not found"})
                    return
                payload = self._read_json()
                result = radar.observe(
                    candidate_observation(payload, location=market_zip)
                )
                discount = result.observation.advertised_discount_percent or 0
                self._json_response(
                    201,
                    {
                        "deal": _signal_dict(result.signal),
                        "qualifies": (
                            result.signal.score >= 40
                            and result.observation.online_available is not False
                            and discount >= minimum_discount_percent
                        ),
                        "minimum_discount_percent": minimum_discount_percent,
                    },
                )
            except BestBuyAPIError as error:
                self._json_response(502, {"error": str(error)})
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self._json_response(400, {"error": str(error)})

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 65536:
                raise ValueError("Request data is empty or too large")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Request data must be a JSON object")
            return payload

        def _json_response(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Deal Radar dashboard: http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()
