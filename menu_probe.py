"""Step 12a: which vehicle-picker systems do our suppliers' home pages use? (free, no AI)

Menus that fill in only after you pick a make are loaded by a picker add-on. Each add-on has its own way of
handing out its lists, so we first count which add-ons are in use, then build a reader for the common ones.
Results go to table supplier_menu_probe.
"""
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from supabase_client import db
import site_probe as sp

SYSTEMS = [
    ("Convermax", r"convermax"),
    ("Searchanise", r"searchanise"),
    ("Amasty Finder (Magento)", r"amfinder|amasty[_-]?finder|/amfinder/"),
    ("Magento Part Finder", r"partfinder|part-finder|vehicle[_-]?finder"),
    ("Shopify YMM app", r"ymm[-_]|year[-_ ]?make[-_ ]?model|sp-ymm|easysearch|partsfinder\.app|ymmsearch"),
    ("WooCommerce YMM", r"ymm_search|wc-ymm|woocommerce-ymm|vehicle-parts-finder|ymm-search"),
    ("PartsLogic / SEMA", r"partslogic|semadata|sema-data"),
    ("Wheel / vehicle API", r"vehicle-?api|wheel-size\.com|driveright"),
    ("NexusPoint / Epicor", r"epicor|nexpart|activant"),
    ("Select boxes (static)", r"<select[^>]+(make|marque|brand|model)"),
]


def probe(row):
    url = row["website_url"]
    if not url.startswith("http"):
        url = "https://" + url
    try:
        final, page = sp.get(url, 1_500_000)
    except Exception as e:
        return {"supplier_id": row["id"], "site": url, "systems": [], "note": f"not reachable: {str(e)[:60]}"}
    low = page.lower()
    found = [name for name, rx in SYSTEMS if re.search(rx, low)]
    picker_words = bool(re.search(r"select (your )?(vehicle|make|year)|shop by vehicle|find parts for your|"
                                  r"choose (your )?(make|vehicle)|vehicle selector|fahrzeug ?w(ä|ae)hlen|choisir (votre )?v(é|e)hicule", low))
    return {"supplier_id": row["id"], "site": final, "systems": found,
            "note": "picker words on page" if picker_words else None}


def main():
    sups = db.select("suppliers", "id,name,active", limit=50000)
    links = {}
    for l in db.select("supplier_links", "supplier_id,url,link_type", limit=50000):
        if l.get("url") and (l.get("link_type") == "homepage" or l["supplier_id"] not in links):
            links[l["supplier_id"]] = l["url"]
    # 8 Dec 2026: weekly run probes only suppliers not probed before (new ones since the last run)
    done = {r["supplier_id"] for r in db.select("supplier_menu_probe", "supplier_id", limit=50000)}
    sups = [{"id": s["id"], "website_url": links[s["id"]]} for s in sups
            if s.get("active") is not False and s["id"] in links and s["id"] not in done]
    print(f"{len(sups)} suppliers to probe", flush=True)
    out = []
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(probe, sups):
            out.append(r)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for r in out:
        if not (r.get("systems") or r.get("note")):
            # no vehicle picker on the home page: nothing for the menu reader to read, so it is
            # not left counted as "waiting" in the daily report
            r["menus_read_at"], r["models_found"] = now, 0
    # 14 Dec 2026: every row in one insert must have the same keys (PostgREST "All object keys must match")
    for r in out:
        r.setdefault("menus_read_at", None)
        r.setdefault("models_found", None)
    for i in range(0, len(out), 200):
        db.insert("supplier_menu_probe", out[i:i + 200])
    tally = {}
    for r in out:
        for s in r["systems"] or ["none found"]:
            tally[s] = tally.get(s, 0) + 1
    words = sum(1 for r in out if r.get("note") == "picker words on page")
    print("\nPicker systems found on home pages:")
    for k, n in sorted(tally.items(), key=lambda x: -x[1]):
        print(f"  {k:28} {n}")
    print(f"  pages with 'select your vehicle' wording: {words}")


if __name__ == "__main__":
    sys.exit(main())
