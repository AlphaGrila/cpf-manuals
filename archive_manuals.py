"""
CPF - Find freely posted factory parts catalogues and manuals (24 Nov 2026; reworked 8 Dec 2026)
================================================================================================
Fit system, Step 3 (manuals library). Free, no AI tokens.

Searches the Internet Archive (archive.org, a public library of scanned books and documents)
for each of our makes, in Steve's order of priority (8 Dec 2026):
  1. parts catalogues / parts books / parts lists
  2. interchange manuals (Hollander and the like, usually several makes in one book)
  3. workshop / shop / service / repair manuals
Owner's handbooks are no longer collected: they carry no part numbers.

Each find goes to staging_documents with its link; nothing is downloaded yet (manual_reader.py
reads them later). A find is kept only when its title names a manual type and, for one-make
searches, the make.

Why it was reworked: with ~3,000 makes it never finished inside the old 1-hour limit and started
again at "A" every week, so most makes were never searched. Now it:
  - works through the three passes in priority order, most important makes first
    (makes with the most models on our vehicle menus), then the rest A-Z;
  - saves where it got to in app_settings (key manuals_finder_progress) and carries on from
    there next run; after the last pass it starts a fresh sweep, which only adds new uploads;
  - stops itself cleanly before the job's time limit (AM_MINUTES, default 320 minutes).

Run:  python -u archive_manuals.py
      AM_BRANDS="Ford,MG"  only these makes (does not touch the saved place)
      AM_DRY=1             report only, save nothing
      AM_PER_MAKE=100      results read per search
      AM_MINUTES=320       stop after this many minutes
      AM_RESTART=1         forget the saved place and start a new sweep
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import scope as _scope
SCOPE = _scope.Scope([])      # replaced with the database lists when the run starts

API = "https://archive.org/advancedsearch.php"
PROGRESS_KEY = "manuals_finder_progress"

# Kinds in priority order. The first pattern that matches the title decides the kind.
KINDS = [("interchange manual", r"interchange"),        # checked first: "parts interchange manual" is an interchange book
         ("parts catalogue", r"parts?\s+(catalog|catalogue|book|list|manual|price list)|illustrated parts|"
                             r"master parts|spare parts|parts and accessories"),
         ("shop manual", r"shop manual|service manual|workshop manual|repair manual|body manual|"
                         r"service guide|repair guide|maintenance manual|overhaul manual")]

# Pass name -> the title words searched for (with the make) on archive.org
PASSES = [("parts catalogue", '(title:(parts) OR title:(catalog) OR title:(catalogue))'),
          ("interchange manual", 'title:(interchange)'),
          ("shop manual", '(title:(workshop) OR title:(shop) OR title:(service) OR title:(repair) '
                          'OR title:(overhaul) OR title:(maintenance))')]

# Interchange books usually cover many makes, so they are also searched once without a make.
INTERCHANGE_GENERAL = ['title:(interchange) AND (title:(parts) OR title:(manual) OR title:(guide))',
                       'title:(hollander)',
                       'title:(interchange) AND (title:(auto) OR title:(car) OR title:(truck) OR title:(motor))']

NOT_VEHICLE = re.compile(r"\b(atari|console|game|printer|computer|laptop|calculator|camera|software|hewlett|"
                         r"tractor|lawn|sewing|typewriter|radio|television|tv|phone|aircraft|airplane|boat|outboard|forklift|tcm|onan|generator|marine|carbon fiber|wholesale)\b", re.I)
VEHICLE = re.compile(r"\b(car|cars|auto|automobile|automotive|motor|motors|truck|trucks|pickup|van|sedan|coupe|roadster|"
                     r"motorcycle|motorcycles|scooter|chassis|body|engine|passenger)\b", re.I)


# 9 Dec 2026: "interchange" also matches data, road and railway books (209 of 219 found were those)
INTERCHANGE_OK = re.compile(r"\b(parts?|hollander|auto|automobile|automotive|car|cars|truck|trucks|pickup|engine|motor|"
                            r"chevy|small block|big-block|big block|bearing|seal|paint code)\b", re.I)
INTERCHANGE_NOT = re.compile(r"\b(data|information|traffic|freight|railway|tape|edi|code for|ascii|"
                             r"civil service|cultural|turnpike|highway|ramp|llc)\b", re.I)


def search(q, rows, page=1):
    params = [("q", q + " AND mediatype:(texts) AND -collection:(inlibrary) AND -collection:(printdisabled)"), ("rows", str(rows)), ("page", str(page)), ("output", "json")] + \
             [("fl[]", f) for f in ("identifier", "title", "year", "date", "licenseurl", "rights", "imagecount")]
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "CollectorPartsFinder/1.0 (manuals library)"})
    last = None
    for attempt in range(3):                       # archive.org is sometimes slow; try again before giving up
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())["response"]["docs"]
        except Exception as e:
            last = e
            time.sleep(5 * (attempt + 1))
    raise last


def kind_of(title):
    return next((k for k, rx in KINDS if re.search(rx, title, re.I)), None)


def load_progress(db):
    rows = db.select("app_settings", "id,setting_value", {"setting_key": f"eq.{PROGRESS_KEY}"}, limit=1)
    if rows:
        try:
            return rows[0]["id"], json.loads(rows[0]["setting_value"] or "{}")
        except ValueError:
            return rows[0]["id"], {}
    return None, {}


def save_progress(db, row_id, state):
    value = json.dumps(state)
    if row_id:
        db.update("app_settings", {"setting_value": value}, {"id": f"eq.{row_id}"})
        return row_id
    made = db.insert("app_settings", {"setting_key": PROGRESS_KEY, "setting_value": value, "setting_type": "json",
                                      "description": "Manuals finder (archive_manuals.py): which pass and make it reached, "
                                                     "so the next run carries on from there. Safe to delete to start over."})
    return made[0]["id"] if made else None


def main():
    from supabase_client import db
    global SCOPE
    SCOPE = _scope.load(db)
    started = time.time()
    only = [b.strip() for b in os.environ.get("AM_BRANDS", "").split(",") if b.strip()]
    per = int(os.environ.get("AM_PER_MAKE", "100"))
    dry = bool(os.environ.get("AM_DRY"))
    budget = float(os.environ.get("AM_MINUTES", "320")) * 60

    brands = [b for b in db.select("brands", "id,name,vehicle_type,country_of_origin", limit=5000)
              if b.get("vehicle_type") != "corporate" and not b["name"].endswith(" Truck")
              and (not only or b["name"] in only)]
    model_names = {}
    for m in db.select("make_model_menu", "brand_id,name", limit=50000):
        n = re.sub(r"\s*\([^)]*\)\s*$", "", m["name"]).strip()
        if len(n) >= 3:
            model_names.setdefault(m["brand_id"], set()).add(n.lower())
    # most important makes first: the more models we list for a make, the sooner it is searched
    # 9 Dec 2026 (Steve): the makes collectors search for most go first, then the rest by how many models we list
    import demand_makes
    brands.sort(key=lambda b: (demand_makes.rank(b["name"]), -len(model_names.get(b["id"], ())), b["name"].lower()))
    by_name = sorted(brands, key=lambda b: -len(b["name"]))   # longest first, so "Austin-Healey" beats "Austin"
    seen = {r["source_url"] for r in db.select("staging_documents", "source_url", limit=200000) if r.get("source_url")}

    row_id, state = (None, {}) if only or dry else load_progress(db)
    if os.environ.get("AM_RESTART") or "pass" not in state or state.get("order") != "demand":
        state = {"pass": 0, "make_index": 0, "general_done": False,
                 "sweep_started": datetime.date.today().isoformat(), "sweeps_done": state.get("sweeps_done", 0),
                 "order": "demand"}
    elif state.get("last_make"):
        # find our place again by make name, in case makes were added or removed since the last run
        names = [b["name"] for b in brands]
        if state["last_make"] in names:
            state["make_index"] = names.index(state["last_make"]) + 1
    print(f"Manuals finder: {len(brands)} makes; starting at pass {state['pass'] + 1} of 3 "
          f"({PASSES[min(state['pass'], 2)][0]}s), make {state['make_index'] + 1}; "
          f"{'dry run, nothing saved' if dry else 'saving finds'}; time allowed {budget / 60:.0f} minutes")

    total, by_kind, searched = 0, {}, 0

    def keep(d, brand, kind_wanted, need_make=True):
        title = d.get("title") if isinstance(d.get("title"), str) else " ".join(d.get("title") or [])
        if not title or NOT_VEHICLE.search(title):
            return None
        kind = kind_of(title)
        if not kind:
            return None
        if kind == "interchange manual" and (not INTERCHANGE_OK.search(title) or INTERCHANGE_NOT.search(title)):
            return None
        if brand is None:                       # general interchange search: tie it to a make if the title names one
            brand = next((b for b in by_name if re.search(r"\b" + re.escape(b["name"]) + r"\b(?!-)", title, re.I)), None)
            if not VEHICLE.search(title) and not brand and kind != "interchange manual":
                return None
        elif need_make:
            if not re.search(r"\b" + re.escape(brand["name"]) + r"\b(?!-)", title, re.I):   # "Austin" not "Austin-Healey"
                return None
            low = title.lower()
            if not VEHICLE.search(title) and kind != "interchange manual" and not any(
                    re.search(r"\b" + re.escape(n) + r"\b", low) for n in model_names.get(brand["id"], ())):
                return None                    # "Jaguar" alone could be anything; needs a vehicle word or model name
        url = "https://archive.org/details/" + d["identifier"]
        if url in seen:
            return None
        years = [int(y) for y in re.findall(r"\b(19[0-9]{2}|18[89][0-9]|20[0-2][0-9])\b", title)]
        if brand and years and min(years) > SCOPE.cutoff(brand, title):
            return None                        # after the collector cut-off
        seen.add(url)
        return {"title": title[:300], "entry_type": "document", "document_type": kind,
                "brand_text": brand["name"] if brand else "Several makes",
                "resolved_brand_id": brand["id"] if brand else None,
                "year_start": min(years) if years else None, "year_end": max(years) if years else None,
                "source_url": url, "source_kind": "archive", "holder": "Internet Archive",
                "file_urls": [f"https://archive.org/download/{d['identifier']}"],
                "summary": f"Found on the Internet Archive; {d.get('imagecount') or '?'} pages; "
                           f"rights: {d.get('rights') or d.get('licenseurl') or 'not stated'}",
                "keywords": [brand["name"] if brand else "interchange", kind],
                "validation_status": "pending", "confidence": 0.6}

    def save(rows, label):
        nonlocal total
        if not rows:
            return
        print(f"  {label:28} {len(rows)} found")
        for r in rows[:3]:
            print(f"      {r['document_type']:20} {r['title'][:90]}")
        if not dry:
            for j in range(0, len(rows), 200):
                db.insert("staging_documents", rows[j:j + 200])
        for r in rows:
            by_kind[r["document_type"]] = by_kind.get(r["document_type"], 0) + 1
        total += len(rows)

    out_of_time = False
    while state["pass"] < len(PASSES) and not out_of_time:
        pname, words = PASSES[state["pass"]]
        print(f"\nPass {state['pass'] + 1} of 3: {pname}s")
        if pname == "interchange manual" and not state.get("general_done") and not only:
            rows = []
            for q in INTERCHANGE_GENERAL:
                for page in range(1, 6):          # up to 500 results per general search
                    try:
                        docs = search(q, 100, page)
                    except Exception as e:
                        print(f"  general interchange search failed {str(e)[:80]}")
                        break
                    searched += 1
                    rows += [r for r in (keep(d, None, pname) for d in docs) if r]
                    time.sleep(1)
                    if len(docs) < 100:
                        break
            save(rows, "Interchange (all makes)")
            state["general_done"] = True
        i = state["make_index"]
        while i < len(brands):
            if time.time() - started > budget:
                out_of_time = True
                break
            b = brands[i]
            if pname == "interchange manual" and not model_names.get(b["id"]) and not only:
                break                         # one-make interchange books exist only for big makes; makes we list no models for are skipped
            try:
                docs = search(f'title:("{b["name"]}") AND {words}', per)
                searched += 1
            except Exception as e:
                print(f"  {b['name']}: search failed {str(e)[:80]}")
                docs = []
            time.sleep(1)
            save([r for r in (keep(d, b, pname) for d in docs) if r], b["name"])
            i += 1
            state["make_index"], state["last_make"] = i, b["name"]
            if not dry and not only and i % 50 == 0:
                row_id = save_progress(db, row_id, state)
                print(f"  ... {i} of {len(brands)} makes done in this pass, {(time.time() - started) / 60:.0f} minutes so far")
        if not out_of_time:
            state["pass"] += 1
            state["make_index"] = 0
            state.pop("last_make", None)

    if state["pass"] >= len(PASSES):
        print(f"\nSweep finished (started {state.get('sweep_started')}). Next run starts a fresh sweep for new uploads.")
        state = {"pass": 0, "make_index": 0, "general_done": False,
                 "sweep_started": datetime.date.today().isoformat(), "sweeps_done": state.get("sweeps_done", 0) + 1,
                 "last_sweep_finished": datetime.date.today().isoformat()}
    else:
        print(f"\nStopped to stay inside the time limit at pass {state['pass'] + 1} of 3, "
              f"make {state['make_index']} of {len(brands)}; next run carries on from there.")
    if not dry and not only:
        save_progress(db, row_id, state)
    print(f"\n{total} manuals found in {searched} searches, {(time.time() - started) / 60:.0f} minutes: {by_kind}")


if __name__ == "__main__":
    main()
    sys.exit(0)
