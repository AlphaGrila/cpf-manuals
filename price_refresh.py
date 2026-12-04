"""Price refresh (Steve 29 Nov 2026). Free, no AI.

  PR_MODE=feeds   nightly: re-read each loaded Shopify / WooCommerce feed and update price, currency and stock of
                  the listings we already have (one feed page holds up to 250 products).
  PR_MODE=pages   daily: re-check about 1/28 of the other suppliers' listings (so every listing is re-checked
                  about once every 4 weeks, a quarter per week). Each product page is read once:
                    - the price is taken from the page's standard product data (schema.org) or its price tags;
                    - if neither exists, the price on file is kept only if that number is still on the page;
                    - a page that is gone (404 / 410) hides the listing.
                  A price is only changed when it is read from the page; otherwise the old price stays, with its
                  "price as of" date unchanged.
"""
import json
import math
import os
import re
import sys
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor

from supabase_client import db
import feed_loader as fl
import site_probe as sp
import jsonld_loader as jl

MODE = os.environ.get("PR_MODE") or "feeds"
DEADLINE = time.time() + 60 * float(os.environ.get("PR_MINUTES") or 300)
LIMIT = int(os.environ.get("PR_LIMIT") or 0)


def feeds():
    # 4 Dec 2026: "status" was never a column here, so this failed every night; only shops already loaded have prices to refresh
    rows = db.select("supplier_feeds", "supplier_id,site,kind", {"kind": "not.is.null", "last_loaded_at": "not.is.null"}, limit=5000)
    done = total_upd = total_chg = 0
    for f in rows:
        if time.time() > DEADLINE:
            print("time limit reached; the rest next night")
            break
        known = {r["url"] for r in db.select("part_listings", "url", {"supplier_id": f"eq.{f['supplier_id']}"},
                                             limit=200000) if r.get("url")}
        if not known:
            continue
        batch, upd, chg = [], 0, 0
        try:
            for it in (fl.shopify(f["site"]) if f["kind"] == "shopify" else fl.woo(f["site"])):
                if it.get("url") in known:
                    batch.append({"url": it["url"], "price": it.get("price"), "currency": it.get("currency"),
                                  "in_stock": it.get("in_stock")})
                if len(batch) >= 500:
                    r = db.rpc("cpf_refresh_prices", {"p_supplier_id": f["supplier_id"], "p_rows": batch}) or {}
                    upd += r.get("updated", 0); chg += r.get("price_changed", 0); batch = []
        except Exception as e:
            print(f"  {f['site']}: feed stopped early ({str(e)[:70]})")
        if batch:
            r = db.rpc("cpf_refresh_prices", {"p_supplier_id": f["supplier_id"], "p_rows": batch}) or {}
            upd += r.get("updated", 0); chg += r.get("price_changed", 0)
        done += 1; total_upd += upd; total_chg += chg
        print(f"  {f['site'][:50]:50} {len(known):6} listings, {upd:6} refreshed, {chg:5} prices changed", flush=True)
    print(f"\nFeed price refresh: {done} suppliers, {total_upd} listings refreshed, {total_chg} prices changed.")


PRICE_META = re.compile(r'(?:property|itemprop|name)=["\'](?:product:price:amount|og:price:amount|price)["\'][^>]*content=["\']([\d.,]+)', re.I)
STOCK_OUT = re.compile(r"out of stock|sold out|currently unavailable|no longer available|discontinued", re.I)


def numbers(text):
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*\.\d{2}\b|\d[\d,]*\b", text)}


def check(row):
    try:
        final, page = sp.get(row["url"], 1_500_000)
    except urllib.error.HTTPError as e:
        return {"id": row["listing_id"], "verified": False, "gone": e.code in (404, 410)}
    except Exception:
        return {"id": row["listing_id"], "verified": False, "gone": False}
    import urllib.parse as up
    if up.urlparse(final).path.rstrip("/").lower() != up.urlparse(row["url"]).path.rstrip("/").lower():
        return {"id": row["listing_id"], "verified": False, "gone": False}   # sent to another page: don't trust it
    item = jl.parse(page, final)
    cur = (row.get("currency") or "").upper()
    if item and item.get("currency") and cur and item["currency"].upper() != cur:
        item = None                                                        # page shows another currency
    if item and item.get("price"):
        return {"id": row["listing_id"], "price": item["price"], "in_stock": item.get("in_stock"),
                "verified": True, "gone": False}
    m = PRICE_META.search(page)
    if m:
        try:
            p = round(float(m.group(1).replace(",", "")), 2)
            return {"id": row["listing_id"], "price": p, "in_stock": False if STOCK_OUT.search(page) else None,
                    "verified": True, "gone": False}
        except ValueError:
            pass
    old = row.get("price")
    if old:
        text = re.sub(r"<[^>]+>", " ", page)
        if {f"{float(old):.2f}", f"{float(old):g}"} & numbers(text):
            return {"id": row["listing_id"], "price": float(old), "in_stock": False if STOCK_OUT.search(text) else None,
                    "verified": True, "gone": False}
    return {"id": row["listing_id"], "verified": False, "gone": False}


def pages():
    n_all = int(os.environ.get("PR_TOTAL") or 0)
    if not n_all:
        try:
            n_all = (db.rpc("cpf_count_recheck_pool", {}) or 0)
        except Exception:
            n_all = 0
    per_day = LIMIT or max(2000, math.ceil(n_all / 28) if n_all else 8000)
    rows = db.rpc("cpf_listings_to_recheck", {"p_limit": per_day}) or []
    print(f"{len(rows)} listings to re-check today (pool {n_all or 'unknown'})", flush=True)
    by_site = {}
    for r in rows:
        by_site.setdefault(r["supplier_id"], []).append(r)
    out, verified, gone = [], 0, 0

    def site_run(items):
        res = []
        for r in items:
            if time.time() > DEADLINE:
                break
            res.append(check(r))
            time.sleep(1.0)                      # polite: one page a second per supplier
        return res

    with ThreadPoolExecutor(8) as ex:            # 8 suppliers at a time
        for res in ex.map(site_run, by_site.values()):
            out += res
            if len(out) >= 500:
                db.rpc("cpf_record_rechecks", {"p_rows": out}); verified += sum(x["verified"] for x in out)
                gone += sum(x["gone"] for x in out); out = []
    if out:
        db.rpc("cpf_record_rechecks", {"p_rows": out}); verified += sum(x["verified"] for x in out)
        gone += sum(x["gone"] for x in out)
    print(f"\nPage price re-check: {len(rows)} listings tried, {verified} prices confirmed or updated, "
          f"{gone} pages gone (hidden).")


if __name__ == "__main__":
    sys.exit(feeds() if MODE == "feeds" else pages())
