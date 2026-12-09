"""OeParts.lt reader (Steve, 8 Dec 2026). Free, no AI.

OeParts lists about 2.2 million genuine OEM parts by number, with a name, condition and a euro price,
but with no vehicle, model or year. Steve's rule: only load parts we can be reasonably sure of, tied to
a make AND a model. For some makes the factory part number itself says which model the part was made
for, so this reader keeps only those numbers:

  Porsche: the first three digits are the model type (356, 644, 901, 902, 914, 924, 928, 930, 931,
  944, 951, 959, 964, 965, 968, 986, 993, 996). Numbers starting 911 or 999 are skipped: Porsche uses
  911 for parts across every 911 generation, old and new, and 999 for general hardware.

Mercedes and VW/Audi decoders come next (Steve's order: Porsche, then Mercedes, then VW/Audi).

  OE_BRAND   porsche (default)
  OE_PAGES   how many list pages to read (default all)
  OE_START   first list page (default 1)
  OE_SAVE    1 = save to the database (default: dry run, saves nothing, prints counts and examples)
"""
import html
import os
import random
import re
import sys
import time
import urllib.request
import uuid
from collections import Counter

from supabase_client import db
import gemini_client
import json

BRAND = os.environ.get("OE_BRAND", "porsche").lower()
SAVE = os.environ.get("OE_SAVE") == "1"
START = int(os.environ.get("OE_START") or 1)
PAGES = int(os.environ.get("OE_PAGES") or 0)
BASE = "https://oeparts.lt/en"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")

# Porsche model-type prefix -> (our make, our model name, first year, last year, plain label)
PORSCHE = {
    "356": ("Porsche", "356", 1948, 1965, "356"),
    "644": ("Porsche", "356", 1955, 1965, "356 A/B/C"),
    "901": ("Porsche", "911 (classic)", 1964, 1989, "911 (1964-89)"),
    "902": ("Porsche", "912", 1965, 1969, "912"),
    "914": ("Porsche", "914", 1969, 1976, "914"),
    "924": ("Porsche", "924", 1976, 1988, "924"),
    "931": ("Porsche", "924", 1979, 1984, "924 Turbo"),
    "928": ("Porsche", "928", 1977, 1995, "928"),
    "930": ("Porsche", "911 (930)", 1975, 1989, "911 (1974-89) / 930 Turbo"),
    "944": ("Porsche", "944", 1982, 1991, "944"),
    "951": ("Porsche", "944", 1985, 1991, "944 Turbo"),
    "959": ("Porsche", "959", 1986, 1993, "959"),
    "964": ("Porsche", "911 (964)", 1989, 1994, "911 (964)"),
    "965": ("Porsche", "911 (964)", 1990, 1994, "911 Turbo (964)"),
    "968": ("Porsche", "968", 1991, 1995, "968"),
    "986": ("Porsche", "Boxster (986)", 1996, 2004, "Boxster (986)"),
    "993": ("Porsche", "911 (993)", 1994, 1998, "911 (993)"),
    "996": ("Porsche", "911 (996)", 1997, 2005, "911 (996)"),
}


def decode(brand, number):
    """(make, model, year_start, year_end, label) when the number says which model it is for, else None."""
    n = number.upper()
    if brand == "porsche":
        if len(n) >= 9 and n[:3].isdigit():
            return PORSCHE.get(n[:3])
    return None


ROW = re.compile(r'<li role=row>(.*?)</li>', re.S)
CELL_P = re.compile(r'<p[^>]*>\s*(.*?)\s*</p>', re.S)
NUM = re.compile(r"copy\('([^']+)'\)")
COND = re.compile(r'<div role=cell>\s*<span[^>]*>\s*([^<]+?)\s*</span>', re.S)
LINK = re.compile(r'href="(https://oeparts\.lt/en/parts/[^"]+)"')
TOTAL = re.compile(r'Page\s+\d+/(\d+)')


def get(url, tries=4):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            if k == tries - 1:
                print(f"  could not read {url}: {e}", flush=True)
                return ""
            time.sleep(5 * (k + 1))


def parse(page):
    out = []
    page = re.sub(r'\s(class|x-data|x-show|x-cloak|x-transition|aria-live|title|type)=("[^"]*"|\S+)', "", page)
    for row in ROW.findall(page):
        m, link = NUM.search(row), LINK.search(row)
        if not m or not link:
            continue
        number = html.unescape(m.group(1)).strip()
        ps = [html.unescape(re.sub(r"<[^>]+>", "", p)).strip() for p in CELL_P.findall(row)]
        name = ps[0] if ps else ""
        price = next((p for p in ps if p.startswith("€")), None)
        cond = COND.search(row)
        out.append({"number": number, "name": name, "url": link.group(1),
                    "condition": cond.group(1).strip().lower() if cond else None,
                    # the list shows the price without VAT; the part page (where the customer lands) shows it
                    # with Lithuanian VAT (21%), so save the page price (checked 9 Dec 2026 on 3 parts)
                    "price": round(float(price.replace("€", "").replace(",", "")) * 1.21, 2) if price else None})
    return out


def nice(name):
    """OeParts names are dealer-system capitals, sometimes German. Keep them readable: Title Case."""
    return " ".join(w if any(c.isdigit() for c in w) else w.capitalize() for w in name.split())


TR_SYS = """You translate Porsche factory parts-catalogue names (German dealer-system abbreviations in capitals, sometimes
already English) into the short plain English name a classic-car owner would search for, e.g. "KETTENSPANNER" ->
"Chain Tensioner", "OELSIEB" -> "Oil Strainer", "Z MOTOR LI VERDECKVERRIEGELUNG" -> "Convertible Top Lock Motor, Left",
"DICHTUNG" -> "Gasket", "STOSSFAENGER" -> "Bumper". Keep part sides (left/right, front/rear), sizes and numbers.
If a name is already English, just tidy its capitals. Never add a car model. Answer JSON only: {"1": "...", "2": "..."}"""
TRANSLATED = {}


def translate(names):
    """German dealer names -> English, with the free Gemini key; unknown ones keep a tidied original."""
    todo = sorted({n for n in names if n not in TRANSLATED})
    for i in range(0, len(todo), 120):
        chunk = todo[i:i + 120]
        user = "\n".join(f"{k + 1}. {n}" for k, n in enumerate(chunk))
        out = {}
        for attempt in range(4):
            try:
                out = json.loads(gemini_client.message(TR_SYS, user, max_tokens=8000))
                break
            except Exception as e:
                print(f"  translation slow ({str(e)[:60]}), retrying", flush=True)
                time.sleep(30 * (attempt + 1))
        for k, n in enumerate(chunk):
            en = str(out.get(str(k + 1)) or "").strip()
            TRANSLATED[n] = en[:200] if 2 <= len(en) <= 200 else None
        time.sleep(8)                                    # free-tier pace


def save(rows, sup):
    translate([r["name"] for r in rows])
    staged = []
    for r in rows:
        make, model, ys, ye, label = r["fit"]
        staged.append({
            "id": str(uuid.uuid4()), "name": (TRANSLATED.get(r["name"]) or nice(r["name"]))[:300],
            "description": f"Genuine Porsche part {r['number']}. Porsche catalogue name: {r['name']}",
            "category_text": None, "item_type": "part", "brand_text": make, "model_text": model,
            "part_numbers": [r["number"]],
            "specifications": {"price": r["price"], "currency": "EUR", "condition": r["condition"],
                               "in_stock": True, "ships_to": "EU, UK, Norway, Switzerland",
                               "name_original": r["name"], "fit_source": f"Porsche part number type {r['number'][:3]} = {label}"},
            "fitments": [{"brand": make, "model": model, "year_start": ys, "year_end": ye, "confidence": 0.9,
                          "raw": f"{make} {label} (from the factory part number {r['number']})"}],
            "image_urls": [], "source_url": r["url"], "confidence": 0.9, "validation_status": "passed",
            "supplier_name": sup["name"], "supplier_id": sup["id"], "source": "supplier_feed",
        })
    for i in range(0, len(staged), 200):
        db.insert("staging_parts", staged[i:i + 200])
    done = 0
    for _ in range(1000):
        res = db.rpc("cpf_promote_feed", {"p_supplier_id": sup["id"], "p_limit": 100}) or {}
        done += res.get("promoted", 0)
        if not res.get("left") or not (res.get("promoted") or res.get("failed")):
            break
    return done


def main():
    sup = None
    if SAVE:
        s = db.select("suppliers", "id,name,active", {"name": "ilike.oeparts%"}, limit=1)
        if not s or s[0].get("active") is False:
            print("OeParts is not an approved, live supplier yet - approve it in the Agent Queue first.")
            return 1
        sup = s[0]
        known = {r["url"] for r in db.select("part_listings", "url", {"supplier_id": f"eq.{sup['id']}"}, limit=500000)}
    else:
        known = set()
    first = get(f"{BASE}/brand/{BRAND}?page={START}")
    m = TOTAL.search(re.sub(r"<[^>]+>", " ", first))
    total = int(m.group(1)) if m else 1
    last = min(total, START + PAGES - 1) if PAGES else total
    print(f"OeParts {BRAND}: list pages {START}-{last} of {total} ({'SAVING' if SAVE else 'dry run, nothing saved'})",
          flush=True)
    seen = Counter()
    by_model, examples, keep, no_name = Counter(), {}, [], 0
    for p in range(START, last + 1):
        page = first if p == START else get(f"{BASE}/brand/{BRAND}?page={p}")
        rows = parse(page)
        seen["rows"] += len(rows)
        for r in rows:
            fit = decode(BRAND, r["number"])
            if not fit:
                seen["skipped (number does not say the model)"] += 1
                continue
            if not r["name"] or r["name"].upper() == r["number"].upper():
                no_name += 1
                continue
            if r["url"] in known:
                seen["already loaded"] += 1
                continue
            r["fit"] = fit
            by_model[fit[4]] += 1
            examples.setdefault(fit[4], []).append(r)
            keep.append(r)
        if SAVE and len(keep) >= 500:
            print(f"  saved {save(keep, sup)} parts (page {p})", flush=True)
            keep = []
        if p % 100 == 0:
            print(f"  page {p}: {seen['rows']} parts read, {sum(by_model.values())} fit a model so far", flush=True)
        time.sleep(0.6)
    if SAVE and keep:
        print(f"  saved {save(keep, sup)} parts", flush=True)
    print(f"\n{seen['rows']} parts read; {sum(by_model.values())} tied to a model by their number; "
          f"{no_name} of those skipped because they have no name; {seen['already loaded']} already loaded")
    for label, n in by_model.most_common():
        print(f"  {label:28} {n}")
    print("\nExamples to check against the site:")
    random.seed(8)
    picks = [r for lst in examples.values() for r in random.sample(lst, min(2, len(lst)))]
    for r in picks[:20]:
        print(f"  {r['number']:14} {nice(r['name'])[:45]:45} EUR {r['price']}  -> {r['fit'][4]}  {r['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
