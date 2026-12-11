"""Supplier parts catalogues (PDF) finder (Steve, 9 Dec 2026). Free, no AI.

Many specialists publish their printed catalogue as a free PDF (part numbers by model and year). Those
are the cleanest fit data there is. This visits our live suppliers that specialise in the makes
collectors search for most (demand_makes.py order: Ford, Chevrolet, Dodge / Mopar, GM first), opens
their home page and up to 4 pages whose link says catalog / catalogue / download / brochure, and
collects links to PDF files whose name or link text says catalog, catalogue, parts or price list.
Each find goes to staging_documents (source_kind 'supplier_pdf', type 'parts catalogue') for
manual_reader.py, which reads the part lines the same way as the Archive manuals.

  SC_SUPPLIERS  how many suppliers per run (default 200; carries on where it stopped via app_settings)
  SC_DRY=1      report only
"""
import html
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse

import demand_makes
from supabase_client import db

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
HREF = re.compile(r'<a\b[^>]*?href\s*=\s*["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', re.I | re.S)
PAGE_HINT = re.compile(r"(?i)catalog|catalogue|katalog|download|brochure|price.?list|literature")
PDF_HINT = re.compile(r"(?i)catalog|catalogue|katalog|parts|price.?list|pricelist|spares")
NOT_CAT = re.compile(r"(?i)terms|privacy|warranty|return|invoice|credit|application|order.?form|instruction|install|"
                     r"manual-install|flyer|menu|policy|resume|job|previous edition|prior edition|old(er)? (edition|catalog)")
N = int(os.environ.get("SC_SUPPLIERS") or 200)
DRY = bool(os.environ.get("SC_DRY"))


def get(url, cap=3_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=25) as r:
        if "html" not in (r.headers.get("Content-Type") or "html"):
            return ""
        return r.read(cap).decode("utf-8", "replace")


def links(page_html, base):
    out = []
    for href, label in HREF.findall(page_html or ""):
        try:
            full = urljoin(base, html.unescape(href.strip()))
        except ValueError:
            continue
        if full.startswith("http"):
            out.append((full, " ".join(re.sub(r"<[^>]+>", " ", html.unescape(label)).split())[:120]))
    return out


def same_site(a, b):
    ha, hb = urlparse(a).netloc.lower().removeprefix("www."), urlparse(b).netloc.lower().removeprefix("www.")
    return ha == hb or ha.endswith("." + hb) or hb.endswith("." + ha)


def pdfs_for(sup):
    site = sup["site"]
    found = {}
    try:
        home = get(site)
    except Exception:
        return sup, [], "could not open"
    pages = [(site, home)]
    picks = [u for u, l in links(home, site) if same_site(u, site) and PAGE_HINT.search(u + " " + l)
             and not u.lower().split("?")[0].endswith(".pdf")]
    for u in list(dict.fromkeys(picks))[:4]:
        try:
            pages.append((u, get(u)))
        except Exception:
            pass
        time.sleep(0.4)
    for base, ph in pages:
        for u, l in links(ph, base):
            if ".pdf" not in u.lower():
                continue
            name = urlparse(u).path.rsplit("/", 1)[-1]
            blob = f"{l} {name}"
            if PDF_HINT.search(blob) and not NOT_CAT.search(blob):
                found[u] = l or name
    return sup, list(found.items())[:20], None


def main():
    brands = {b["id"]: b["name"] for b in db.select("brands", "id,name", limit=5000)}
    sb = {}
    for r in db.select("supplier_brands", "supplier_id,brand_id", limit=50000):
        sb.setdefault(r["supplier_id"], []).append(brands.get(r["brand_id"]))
    sites = {}
    for r in db.select("supplier_links", "supplier_id,url", limit=50000):
        if r.get("url") and r["supplier_id"] not in sites:
            sites[r["supplier_id"]] = r["url"]
    sups = [s for s in db.select("suppliers", "id,name,active", {"active": "eq.true"}, limit=10000) if s["id"] in sites]
    for s in sups:
        s["site"] = sites[s["id"]]
        s["makes"] = [m for m in sb.get(s["id"], []) if m]
    # most-searched makes first; specialists (few makes) before general shops
    sups.sort(key=lambda s: (min([demand_makes.rank(m) for m in s["makes"]] or [999]), len(s["makes"]) or 99))
    import json
    prog = db.select("app_settings", "id,setting_value", {"setting_key": "eq.supplier_catalogs_progress"}, limit=1)
    done = set(json.loads(prog[0]["setting_value"] or "{}").get("done", [])) if prog else set()
    todo = [s for s in sups if s["id"] not in done][:N]
    print(f"Supplier catalogues: {len(sups)} live suppliers, {len(done)} already looked at; reading {len(todo)} now")
    staged_rows = db.select("staging_documents", "source_url,holder", limit=200000)
    seen = {r["source_url"] for r in staged_rows if r.get("source_url")}
    # 10 Dec 2026: newest edition only - skip a PDF when the same supplier already has this catalogue in the
    # same or a newer edition (catalog2023.pdf vs catalog2025.pdf), or the same file under www./no-www.
    import editions
    have = {}
    for r in staged_rows:
        if r.get("source_url") and r.get("holder"):
            k = (r["holder"], editions.key(r["source_url"]))
            have[k] = max(have.get(k, 0), editions.year(r["source_url"]))
    rows = []
    with ThreadPoolExecutor(8) as ex:
        for sup, pdfs, err in ex.map(pdfs_for, todo):
            done.add(sup["id"])
            if pdfs:
                print(f"  {sup['name'][:45]:45} {len(pdfs)} catalogue PDF(s)  [{', '.join(sup['makes'][:3])}]")
            newest = {}
            for url, label in pdfs:
                k = editions.key(url)
                if k not in newest or editions.year(url, label) > editions.year(*newest[k]):
                    newest[k] = (url, label)
            pdfs = list(newest.values())
            for url, label in pdfs:
                k = (sup["name"], editions.key(url))
                if url in seen or (k in have and have[k] >= editions.year(url, label)):
                    continue
                have[k] = editions.year(url, label)
                seen.add(url)
                one = sup["makes"][0] if len(sup["makes"]) == 1 else None
                # 9 Dec 2026: years from 2000 on are the catalogue's edition year ("2026 catalog"), not the cars it covers
                years = [int(y) for y in re.findall(r"\b(19[0-9]{2})\b", label + " " + url)]
                rows.append({"title": f"{sup['name']}: {label}"[:300], "entry_type": "document",
                             "document_type": "parts catalogue",
                             "brand_text": one or (", ".join(sup["makes"][:4]) or "Several makes"),
                             "resolved_brand_id": next((k for k, v in brands.items() if v == one), None) if one else None,
                             "year_start": min(years) if years else None, "year_end": max(years) if years else None,
                             "source_url": url, "source_kind": "supplier_pdf", "holder": sup["name"],
                             "file_urls": [url], "summary": f"Catalogue PDF published by {sup['name']} on {sup['site']}",
                             "keywords": sup["makes"][:6] + ["supplier catalogue"],
                             "validation_status": "pending", "confidence": 0.7})
    print(f"\n{len(rows)} new catalogue PDFs found")
    for r in rows[:15]:
        print(f"  {r['brand_text'][:25]:25} {r['title'][:80]}")
    if DRY:
        return 0
    for j in range(0, len(rows), 200):
        db.insert("staging_documents", rows[j:j + 200])
    val = json.dumps({"done": sorted(done)})
    if prog:
        db.update("app_settings", {"setting_value": val}, {"id": f"eq.{prog[0]['id']}"})
    else:
        db.insert("app_settings", [{"setting_key": "supplier_catalogs_progress", "setting_value": val,
                                    "setting_type": "json",
                                    "description": "Supplier catalogue PDF finder: suppliers already looked at"}])
    return 0


if __name__ == "__main__":
    sys.exit(main())
