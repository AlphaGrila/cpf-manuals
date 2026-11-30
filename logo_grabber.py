"""Supplier logos (Steve 29 Nov 2026): open each supplier's home page in a headless browser, find the logo in the
page header, take a picture of just that element, and save it for Steve to check. Free, no AI.

How the logo is found (first that works):
  1. an <img>/<svg> inside the header or top bar whose src, alt, class or id mentions "logo", or the image inside
     the link to the home page;
  2. the site's large app icon (apple-touch-icon, 180px).
The picture is cropped to the element, saved to storage (supplier-logos/agent/<supplier id>.png), and the supplier
is marked logo_status = 'needs review' with logo_candidate_url. Nothing is shown on the site until Steve approves
it in Admin. Sites where nothing is found are marked 'not found' (Steve can upload one, or use the placeholder).

  LG_LIMIT=40 python logo_grabber.py      LG_ONLY=<text in name>     LG_DRY=1
"""
import asyncio
import json
import os
import sys
import time
import urllib.request

from supabase_client import db

LIMIT = int(os.environ.get("LG_LIMIT") or 40)
ONLY = os.environ.get("LG_ONLY")
DRY = bool(os.environ.get("LG_DRY"))
URL = db.url                                   # the helper knows the project address
KEY = os.environ["SUPABASE_SERVICE_KEY"]

FIND = """() => {
  const ok = el => { const r = el.getBoundingClientRect(); return r.width >= 40 && r.height >= 16 && r.width <= 700 && r.height <= 300 && r.top < 400; };
  const tag = (el, i) => { el.setAttribute('data-cpf-logo', String(i)); return i; };
  const imgs = Array.from(document.querySelectorAll('header img, header svg, [class*="header" i] img, [class*="header" i] svg, nav img, img, svg'));
  const said = el => ((el.getAttribute('src') || '') + ' ' + (el.getAttribute('alt') || '') + ' ' + (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className || '') + ' ' + (el.id || '') + ' ' + ((el.closest('a,div,span') || {}).className || '')).toLowerCase();
  let pick = imgs.find(el => ok(el) && /logo|brand/.test(said(el)));
  if (!pick) { const home = Array.from(document.querySelectorAll('a[href="/"], a[href="./"], a[href="' + location.origin + '/"], a[href="' + location.origin + '"]'));
               for (const a of home) { const el = a.querySelector('img, svg'); if (el && ok(el)) { pick = el; break; } } }
  if (!pick) { const boxes = Array.from(document.querySelectorAll('[class*="logo" i], [id*="logo" i]'));
               pick = boxes.find(el => ok(el) && (el.querySelector('img,svg') || getComputedStyle(el).backgroundImage !== 'none')); }
  if (pick) { tag(pick, 1); return {how: 'page logo'}; }
  const icon = document.querySelector('link[rel="apple-touch-icon"], link[rel="apple-touch-icon-precomposed"], link[rel="icon"][sizes="192x192"]');
  if (icon) return {how: 'app icon', href: new URL(icon.getAttribute('href'), location.href).href};
  return null;
}"""


def upload(path, data):
    req = urllib.request.Request(f"{URL}/storage/v1/object/supplier-logos/{path}", data=data, method="POST",
                                 headers={"Authorization": f"Bearer {KEY}", "apikey": KEY,
                                          "Content-Type": "image/png", "x-upsert": "true"})
    urllib.request.urlopen(req, timeout=30).read()
    return f"{URL}/storage/v1/object/public/supplier-logos/{path}"


async def grab(browser, sup, url):
    ctx = await browser.new_context(viewport={"width": 1366, "height": 900}, user_agent=(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"))
    page = await ctx.new_page()
    try:
        await page.goto(url, timeout=35000, wait_until="domcontentloaded")
        await page.wait_for_timeout(3500)
        for sel in ["button:has-text('Accept')", "button:has-text('I agree')", "button:has-text('Got it')",
                    "[aria-label='Close']", "button:has-text('No thanks')"]:
            try:
                b = page.locator(sel).first
                if await b.is_visible(timeout=500):
                    await b.click(timeout=1500)
            except Exception:
                pass
        found = await page.evaluate(FIND)
        if not found:
            return None, "no logo found on the home page"
        if found["how"] == "page logo":
            el = page.locator("[data-cpf-logo='1']").first
            png = await el.screenshot(timeout=10000, omit_background=True)
        else:
            resp = await page.request.get(found["href"], timeout=15000)
            if not resp.ok:
                return None, "app icon did not load"
            png = await resp.body()
        if len(png) < 400:
            return None, "picture too small"
        return png, found["how"]
    except Exception as e:
        return None, f"page error: {str(e)[:60]}"
    finally:
        await ctx.close()


async def run():
    from playwright.async_api import async_playwright
    sups = db.select("suppliers", "id,name,logo_url,logo_status,active", limit=10000)
    links = {}
    for l in db.select("supplier_links", "supplier_id,url,link_type", limit=50000):
        if l.get("url") and (l.get("link_type") == "homepage" or l["supplier_id"] not in links):
            links[l["supplier_id"]] = l["url"]
    todo = [s for s in sups if s.get("active") is not False and s["id"] in links and not (s.get("logo_url") or "").strip()
            and not s.get("logo_status")]
    if ONLY:
        todo = [s for s in sups if ONLY.lower() in s["name"].lower() and s["id"] in links]
    todo = todo[:LIMIT]
    print(f"{len(todo)} suppliers without a logo to try", flush=True)
    got = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        sem = asyncio.Semaphore(4)

        async def one(s):
            nonlocal got
            async with sem:
                url = links[s["id"]] if links[s["id"]].startswith("http") else "https://" + links[s["id"]]
                png, how = await grab(browser, s, url)
                stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                if png:
                    got += 1
                    print(f"  found  {s['name'][:45]:45} ({how}, {len(png)//1024} KB)", flush=True)
                    if not DRY:
                        pub = upload(f"agent/{s['id']}.png", png)
                        db.update("suppliers", {"logo_candidate_url": pub + f"?v={int(time.time())}",
                                                "logo_status": "needs review", "logo_checked_at": stamp},
                                  {"id": f"eq.{s['id']}"})
                else:
                    print(f"  none   {s['name'][:45]:45} {how}", flush=True)
                    if not DRY:
                        db.update("suppliers", {"logo_status": "not found", "logo_checked_at": stamp},
                                  {"id": f"eq.{s['id']}"})
        await asyncio.gather(*(one(s) for s in todo))
        await browser.close()
    print(f"\nLogos found for {got} of {len(todo)} suppliers; they wait for Steve's check in Admin.")


if __name__ == "__main__":
    asyncio.run(run())
