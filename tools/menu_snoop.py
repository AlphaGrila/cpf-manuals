"""Print the page code around a picker add-on on a few sites, to learn how each add-on serves its lists."""
import os, re, sys
sys.path.insert(0, ".")
import site_probe as sp
for site in os.environ["SITES"].split(","):
    try:
        final, page = sp.get(site.strip(), 2_000_000)
    except Exception as e:
        print("##", site, "failed", e); continue
    print("\n##########", final, len(page))
    for rx in os.environ.get("PAT", "convermax|amfinder|ymm").split("|"):
        for m in list(re.finditer(rx, page, re.I))[:6]:
            print(f"--- [{rx}] ...{page[max(0,m.start()-250):m.end()+350]!r}")
    for m in list(re.finditer(r'<script[^>]+src=["\']([^"\']+)', page))[:40]:
        if re.search(os.environ.get("PAT", "convermax|amfinder|ymm"), m.group(1), re.I):
            print("SCRIPT", m.group(1))
for u in [x for x in os.environ.get("RAW", "").split(",") if x.strip()]:
    try:
        final, body = sp.get(u.strip(), 3_000_000)
        print("\n@@@@", final, len(body)); print(body[:2500])
        for k in re.findall(r'"(?:fieldName|field|facetName|name)"\s*:\s*"([^"]{2,40})"', body)[:60]:
            pass
    except Exception as e:
        print("@@@@", u, "failed", e)
