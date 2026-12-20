"""Step 12b: read suppliers' vehicle-picker menus that fill in after you choose (free, no AI).

Opens each supplier's home page in a real (headless) browser, finds the Make menu (5+ of our makes) and, for each
of our makes in it, chooses that make and reads the Model menu that appears. Year-first pickers (Year > Make >
Model) are read for a few collector years. Only menu NAMES are read; no parts data.

Findings go to supplier_menu_findings (kind 'model', with on_our_list). New model names are NOT added to our list
here: the weekly vehicle review adds a name only when 2 different suppliers show it for the same make and a
source confirms it.

  MB_LIMIT=60 python menu_browser.py      (MB_DRY=1 report only)
"""
import asyncio
import os
import re
import sys
import time

from supabase_client import db

LIMIT = int(os.environ.get("MB_LIMIT") or 60)
DRY = bool(os.environ.get("MB_DRY"))
ONLY = os.environ.get("MB_ONLY")
PER_SITE = int(os.environ.get("MB_PER_SITE") or 60)          # make choices per site
YEARS = [1965, 1972, 1985, 1998]
SITE_SECS = int(os.environ.get("MB_SITE_SECS") or 240)
DEADLINE = time.time() + 60 * float(os.environ.get("MB_MINUTES") or 300)


def norm(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


async def options(page):
    return await page.evaluate("""() => Array.from(document.querySelectorAll('select')).map((s, i) => ({
        i, name: s.name || s.id || '', disabled: s.disabled,
        visible: !!(s.offsetWidth || s.offsetHeight || s.getClientRects().length),
        opts: Array.from(s.options).map(o => (o.textContent || '').trim()).filter(t => t)}))""")


async def choose(page, idx, label):
    """Pick an option by its text, also in hidden menus (styled pickers hide the real select)."""
    ok = await page.evaluate("""([idx, label]) => {
        const s = document.querySelectorAll('select')[idx]; if (!s) return false;
        const o = Array.from(s.options).find(o => (o.textContent || '').trim() === label); if (!o) return false;
        s.value = o.value; o.selected = true;
        for (const ev of ['input', 'change']) s.dispatchEvent(new Event(ev, {bubbles: true}));
        if (window.jQuery) { try { window.jQuery(s).trigger('change'); } catch (e) {} }
        return true; }""", [idx, label])
    if not ok:
        raise ValueError("option not found")
    try:
        await page.wait_for_load_state("networkidle", timeout=3000)
    except Exception:
        pass
    await page.wait_for_timeout(700)


def is_years(opts):
    ys = [o for o in opts if re.fullmatch(r"(19|20)\d\d", o)]
    return len(ys) >= 5 and len(ys) >= 0.6 * len(opts)


async def read_site(browser, sup, url, bnorm, models, only_brand=None):
    found = []
    ctx = await browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
    page = await ctx.new_page()
    try:
        await page.goto(url, timeout=35000, wait_until="domcontentloaded")
        await page.wait_for_timeout(4000)
        sels = await options(page)

        def find_make(ss):
            best = None
            for s in ss:
                hits = [o for o in s["opts"] if norm(o) in bnorm]
                named = re.search(r"(?i)make|marque|brand|manufacturer", s["name"] or "")
                if (len(hits) >= 5 or (named and len(hits) >= 3)) and (best is None or len(hits) > best[1]):
                    best = (s, len(hits))
            return best[0] if best else None

        async def models_after_make(make_sel, base, cap=PER_SITE):
            n, last = 0, None
            for o in make_sel["opts"]:
                if n >= cap or time.time() > DEADLINE:
                    break
                b = bnorm.get(norm(o))
                if not b:
                    continue
                n += 1
                try:
                    await choose(page, make_sel["i"], o)
                except Exception:
                    continue
                after = await options(page)
                for s in after:
                    if s["i"] == make_sel["i"] or is_years(s["opts"]) or s["i"] in base:
                        continue
                    before = base_opts.get(s["i"], [])
                    opts = [x for x in s["opts"] if not re.match(r"(?i)^(-+|select|choose|all|any|model|--)", x)]
                    if not_models(opts):                 # a list of makes or years, not models (19 Dec 2026)
                        continue
                    opts = [x for x in opts if not_model_word(x) is False]
                    if len(opts) >= 1 and opts != before and opts != last:   # unchanged list = menu did not refresh
                        last = opts
                        for x in opts:
                            found.append({"supplier_id": sup["id"], "brand_id": b["id"], "kind": "model",
                                          "option_text": x[:120], "page_url": url,
                                          "on_our_list": norm(x) in models.get(b["id"], set())})
                        break

        def not_model_word(x, makes_too=False):
            """True when an option is a year or a heading such as 'Automotive Brand' (and, for the
            whole-list test only, a make name: single make names are kept, as Rambler or Imperial
            are real models)."""
            t = x.strip()
            return bool((makes_too and norm(t) in bnorm) or re.fullmatch(r"(18|19|20)\d\d", t)
                        or re.fullmatch(r"(?i)(automotive )?(brand|make|marque|year)s?", t))

        def not_models(opts):
            """A whole list of makes or of years is not a model list (19 Dec 2026: one shop's make list
            and another's years were saved as models under every make)."""
            if not opts:
                return False
            bad = sum(1 for x in opts if not_model_word(x, makes_too=True))
            return bad >= max(1, 0.5 * len(opts))

        base_opts = {s["i"]: s["opts"] for s in sels}
        make_sel = find_make(sels)
        if os.environ.get("MB_DEBUG"):
            print(f"    DEBUG {url}: {len(sels)} selects: " + " || ".join(
                f"{s['name'][:20]}({len(s['opts'])}{',off' if s['disabled'] else ''}{',hidden' if not s['visible'] else ''}): "
                f"{', '.join(s['opts'][:6])}" for s in sels[:8]), flush=True)
        if make_sel and not make_sel["disabled"]:
            await models_after_make(make_sel, set())
        else:
            year_sel = next((s for s in sels if is_years(s["opts"])), None)
            if year_sel:
                for y in YEARS:
                    if str(y) not in year_sel["opts"] or time.time() > DEADLINE:
                        continue
                    try:
                        await choose(page, year_sel["i"], str(y))
                    except Exception:
                        continue
                    await page.wait_for_timeout(1500)
                    ss = await options(page)
                    base_opts = {s["i"]: s["opts"] for s in ss}
                    if os.environ.get("MB_DEBUG"):
                        print(f"    DEBUG after year {y}: " + " || ".join(f"{s['name'][:20]}({len(s['opts'])}): "
                              f"{', '.join(s['opts'][:6])}" for s in ss[:5]), flush=True)
                    ms = find_make(ss)
                    if ms:
                        await models_after_make(ms, {year_sel["i"]}, cap=10)
                    elif only_brand:                     # Year > Model picker on a one-make shop (e.g. Ford only)
                        for s2 in ss:
                            if s2["i"] == year_sel["i"] or is_years(s2["opts"]) or not re.search(r"(?i)model", s2["name"] or ""):
                                continue
                            opts = [x for x in s2["opts"] if not re.match(r"(?i)^(-+|select|choose|all|any|model|--)", x)]
                            if not_models(opts):
                                continue
                            opts = [x for x in opts if not_model_word(x) is False]
                            for x in opts:
                                found.append({"supplier_id": sup["id"], "brand_id": only_brand, "kind": "model",
                                              "option_text": x[:120], "page_url": url,
                                              "on_our_list": norm(x) in models.get(only_brand, set())})
                            break
    except Exception as e:
        return found, f"{str(e)[:70]}"   # (partial results kept)
    finally:
        await ctx.close()
    seen, out = set(), []
    for f in found:
        k = (f["brand_id"], norm(f["option_text"]))
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out, None


async def run():
    from playwright.async_api import async_playwright
    brands = db.select("brands", "id,name", {"active": "eq.true"}, limit=5000)
    bnorm = {norm(b["name"]): b for b in brands}
    for a in db.select("brand_aliases", "brand_id,alias", limit=10000):
        b = next((x for x in brands if x["id"] == a["brand_id"]), None)
        if b:
            bnorm.setdefault(norm(a["alias"]), b)
    models = {}
    for m in db.select("models", "brand_id,name", {"active": "eq.true"}, limit=200000):
        models.setdefault(m["brand_id"], set()).add(norm(m["name"]))
    probe = db.select("supplier_menu_probe", "id,supplier_id,site,systems,note,menus_read_at",
                      {"menus_read_at": "is.null"}, limit=5000)
    todo = [p for p in probe if (p.get("systems") or p.get("note")) and p.get("site")]
    if ONLY:
        todo = [p for p in probe if ONLY.lower() in (p.get("site") or "").lower()]
    sups = {s["id"]: s for s in db.select("suppliers", "id,name", limit=50000)}
    sb = {}
    for r in db.select("supplier_brands", "supplier_id,brand_id", limit=100000):
        sb.setdefault(r["supplier_id"], set()).add(r["brand_id"])
    todo = [p for p in todo if p["supplier_id"] in sups][:LIMIT]
    print(f"{len(todo)} supplier sites to read this run", flush=True)
    total, with_models = [], 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        sem = asyncio.Semaphore(4)

        async def one(p):
            nonlocal with_models
            if time.time() > DEADLINE:
                return
            async with sem:
                sup = sups[p["supplier_id"]]
                try:
                    found, err = await asyncio.wait_for(read_site(browser, sup, p["site"], bnorm, models,
                                                                 next(iter(sb[sup["id"]])) if len(sb.get(sup["id"], ())) == 1 else None), SITE_SECS)
                except asyncio.TimeoutError:
                    found, err = [], f"stopped after {SITE_SECS}s"
                makes = len({f["brand_id"] for f in found})
                new = sum(1 for f in found if not f["on_our_list"])
                print(f"  {sup['name'][:40]:40} {len(found):5} model names for {makes:3} makes, {new:4} not on our list"
                      f"{' | ' + err if err else ''}", flush=True)
                if found:
                    with_models += 1
                total.extend(found)
                if not DRY:
                    if found:
                        rows = [{k: v for k, v in f.items() if k != "on_our_list"} for f in found]
                        for i in range(0, len(rows), 500):
                            db._request("POST", "/rest/v1/supplier_menu_findings", body=rows[i:i + 500])
                    db.update("supplier_menu_probe", {"menus_read_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                      "models_found": len(found)}, {"id": f"eq.{p['id']}"})
        await asyncio.gather(*(one(p) for p in todo))
        await browser.close()
    new = {}
    for f in total:
        if not f["on_our_list"]:
            new.setdefault((f["brand_id"], f["option_text"]), set()).add(f["supplier_id"])
    names = {b["id"]: b["name"] for b in brands}
    print(f"\n{with_models} of {len(todo)} sites gave model menus; {len(total)} model names read; "
          f"{len(new)} make+model names not on our list{' (dry run)' if DRY else ''}")
    for (bid, t), s in sorted(new.items(), key=lambda x: -len(x[1]))[:40]:
        print(f"  {len(s)} supplier(s)  {names.get(bid)}  {t}")


if __name__ == "__main__":
    asyncio.run(run())
