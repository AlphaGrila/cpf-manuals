"""
CPF - Do shop manuals add part numbers our parts books don't have? (9 Dec 2026, Steve)
=====================================================================================
For 10 shop manuals whose make, model and years are also covered by a parts catalogue or
interchange book, pull the free Internet Archive text of both and compare the part numbers.
Free: no AI, saves nothing. Prints, per pair:
  - shop pages, and how many pages carry any part number
  - distinct part numbers in the shop manual, and the share also in the parts book
  - a sample of numbers only the shop manual has, with the words around them (so we can see
    whether they are real parts or tool numbers / spec codes)
Run: python shop_vs_parts.py
"""
import json
import re
import urllib.parse
import urllib.request

PAIRS = [  # (shop manual, parts/interchange book)
    ("jeepwranglertjfactoryservicemanual1999ocr1240pages", "1999jeepwranglertjpartsmanualocr291pages"),
    ("jeepcherokeexjfactoryservicemanual1997ocr1724pages", "1997jeepcherokeexjpartsmanualocr957pages"),
    ("jeepcherokeexjfactoryservicemanual2000version2ocr1526pages", "2000jeepcherokeexjpartsmanualocr441pages"),
    ("jeepgrandcherokeewjfactoryservicemanual1999through2004ocr2059pages", "1999jeepgrandcherokeewjpartsmanualocr459pages"),
    ("1988-dodge-trucks-service-manual-with-ocr", "1988-89-dodge-truck-parts-catalog-light-duty-81-690-1627"),
    ("1989-ford-truck-shop-manual-volume-a-light-duty-truck-volume-1-of-2",
     "fordmpcmasterpartscatalogfps8472atext1980through1989lighttruckmarch1994ocr3490pages"),
    ("1989-ford-truck-shop-manual-volume-b-light-duty-truck",
     "fordmpcmasterpartscatalogfps8472atext1980through1989lighttruckmarch1994ocr3490pages"),
    ("1991-ford-truck-shop-manual-body-chassis-electrical-vol-1-of-2",
     "fordmpcmasterpartscatalogfps8472atext1980through1989lighttruckmarch1994ocr3490pages"),
    ("KawasakiNinjaZX11ZZR1100MotorcycleServiceManualSupplementZX1100C1C219901991",
     "KawasakiZX1100C1ZZR11001990ForEuropeanMarketMotorcyclePartsCatalog"),
    ("bwb_Y0-EAO-244", "chevroletpickupp0000herd"),
    ("1987-ford-taurus-mercury-sable-factory-service-manual-portrait",
     "fordmpcmasterpartscatalogfps8472atext1980through1989lighttruckmarch1994ocr3490pages"),
]
# part-number shapes: Ford (E9TZ-9424-A), Mopar/Jeep/GM (7-8 digits, optional 2-letter suffix),
# Kawasaki/Japanese (92055-1118), and dashed letter+digit codes
PN = re.compile(r"\b(?:[A-Z0-9]{4}-\d{4,5}-[A-Z]{1,2}|\d{7,8}(?:[A-Z]{2})?|\d{5}-\d{4}(?:-[A-Z0-9]{1,4})?)\b")
FORD_BASIC = re.compile(r"\b[A-Z0-9]{4}-(\d{4,5})-[A-Z]{1,2}\b")


def get(url, cap=200_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": "CollectorPartsFinder/1.0 (manuals library)"})
    for n in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read(cap)
        except Exception:
            if n == 2:
                raise


def text(ident):
    meta = json.loads(get(f"https://archive.org/metadata/{urllib.parse.quote(ident)}"))
    f = [x["name"] for x in meta.get("files", []) if x["name"].endswith("_djvu.txt")]
    if not f:
        return None
    return get(f"https://archive.org/download/{ident}/{urllib.parse.quote(f[0])}").decode("utf-8", "replace")


def nums(t):
    t = t.upper()
    return {m.group(0).replace(" ", "") for m in PN.finditer(t) if not re.fullmatch(r"(19|20)\d{5,6}", m.group(0))}


def main():
    total = {"shop": 0, "both": 0}
    for shop, parts in PAIRS:
        try:
            st, pt = text(shop), text(parts)
        except Exception as e:
            print(f"\n## {shop}\n   could not download ({str(e)[:80]})")
            continue
        if not st or not pt:
            print(f"\n## {shop}\n   no free text version ({'shop' if not st else 'parts book'})")
            continue
        pages = st.split("\f") if "\f" in st else [st[i:i + 4000] for i in range(0, len(st), 4000)]
        with_pn = sum(1 for p in pages if PN.search(p.upper()))
        S, P = nums(st), nums(pt)
        psq = re.sub(r"[^A-Z0-9]", "", pt.upper())
        both = {n for n in S if n in P or re.sub(r"[^A-Z0-9]", "", n) in psq}
        only = sorted(S - both)
        total["shop"] += len(S)
        total["both"] += len(both)
        print(f"\n## SHOP {shop}\n   vs PARTS {parts}")
        print(f"   shop: {len(pages)} pages, {with_pn} with any part number; parts book: {len(P)} part numbers")
        print(f"   shop part numbers: {len(S)}; also in parts book: {len(both)} "
              f"({100 * len(both) / max(1, len(S)):.0f}%); shop-only: {len(only)}")
        up = st.upper()
        for n in only[:10]:
            i = up.find(n)
            ctx = re.sub(r"\s+", " ", st[max(0, i - 60):i + 60])
            print(f"      only-in-shop {n:16} ...{ctx}...")
        print("   SHOPONLY_JSON " + json.dumps(only[:300]))
    print(f"\nALL PAIRS: {total['shop']} shop part numbers, {total['both']} also in the matching parts book "
          f"({100 * total['both'] / max(1, total['shop']):.0f}%)")


if __name__ == "__main__":
    main()
